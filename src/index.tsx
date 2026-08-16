import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  TextField,
  Focusable,
  staticClasses,
} from "@decky/ui";
import {
  addEventListener,
  removeEventListener,
  callable,
  definePlugin,
} from "@decky/api";
import { useEffect, useRef, useState } from "react";
import { FaHatWizard } from "react-icons/fa";

// --- backend bindings -------------------------------------------------------
const send = callable<[string], { ok: boolean; error?: string }>("send");
const stop = callable<[], { ok: boolean }>("stop");
const getStatus = callable<[], any>("get_status");
const setKey = callable<[string, string], { ok: boolean }>("set_key");
const confirmResponse = callable<[string, boolean], void>("confirm_response");
const clearHistory = callable<[], { ok: boolean }>("clear_history");

type OrbState = "idle" | "thinking" | "speaking";
type Msg = { role: "user" | "assistant"; text: string };

// --- the orb: one lightweight element, ~3 visible states, renders only while
// the panel is open (Steam unmounts QAM content when closed). Cheap on the APU.
function Orb({ state }: { state: OrbState }) {
  const color =
    state === "thinking" ? "#8a5cff" : state === "speaking" ? "#4ad6ff" : "#3a4a66";
  const anim =
    state === "thinking" ? "rune-spin 1.4s linear infinite" : "rune-pulse 2.4s ease-in-out infinite";
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: "8px 0" }}>
      <style>{`
        @keyframes rune-pulse { 0%,100%{transform:scale(1);opacity:.85} 50%{transform:scale(1.08);opacity:1} }
        @keyframes rune-spin  { from{transform:rotate(0)} to{transform:rotate(360deg)} }
      `}</style>
      <div
        style={{
          width: 64,
          height: 64,
          borderRadius: "50%",
          background: `radial-gradient(circle at 35% 30%, ${color}, #10131c 75%)`,
          boxShadow: `0 0 24px ${color}`,
          animation: anim,
        }}
      />
    </div>
  );
}

function Content() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [orb, setOrb] = useState<OrbState>("idle");
  const [activity, setActivity] = useState<string>("");
  const [confirm, setConfirm] = useState<{ id: string; desc: string } | null>(null);
  const streaming = useRef(false);

  // Append streamed text to the last assistant message (create if needed).
  const appendAssistant = (chunk: string) => {
    setMessages((prev) => {
      const next = [...prev];
      if (!next.length || next[next.length - 1].role !== "assistant" || !streaming.current) {
        next.push({ role: "assistant", text: chunk });
        streaming.current = true;
      } else {
        next[next.length - 1] = {
          role: "assistant",
          text: next[next.length - 1].text + chunk,
        };
      }
      return next;
    });
  };

  useEffect(() => {
    const onText = (t: string) => {
      setOrb("speaking");
      appendAssistant(t);
    };
    const onThinking = (_t: string) => setOrb("thinking");
    const onTool = (name: string, _input: any) => setActivity(`⚙ ${name}`);
    const onDone = () => {
      streaming.current = false;
      setOrb("idle");
      setActivity("");
    };
    const onError = (msg: string) => {
      streaming.current = false;
      setOrb("idle");
      setMessages((p) => [...p, { role: "assistant", text: `⚠ ${msg}` }]);
    };
    const onConfirm = (id: string, desc: string) => setConfirm({ id, desc });

    addEventListener("rune_text", onText);
    addEventListener("rune_thinking", onThinking);
    addEventListener("rune_tool", onTool);
    addEventListener("rune_done", onDone);
    addEventListener("rune_error", onError);
    addEventListener("rune_confirm", onConfirm);
    return () => {
      removeEventListener("rune_text", onText);
      removeEventListener("rune_thinking", onThinking);
      removeEventListener("rune_tool", onTool);
      removeEventListener("rune_done", onDone);
      removeEventListener("rune_error", onError);
      removeEventListener("rune_confirm", onConfirm);
    };
  }, []);

  const submit = async () => {
    const text = input.trim();
    if (!text) return;
    setMessages((p) => [...p, { role: "user", text }]);
    setInput("");
    setOrb("thinking");
    streaming.current = false;
    const res = await send(text);
    if (!res.ok) onErrorInline(res.error || "busy");
  };
  const onErrorInline = (msg: string) =>
    setMessages((p) => [...p, { role: "assistant", text: `⚠ ${msg}` }]);

  return (
    <>
      <Orb state={orb} />

      {confirm && (
        <PanelSection title="Confirm">
          <PanelSectionRow>
            <div style={{ fontSize: 12, opacity: 0.9 }}>{confirm.desc}</div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() => {
                confirmResponse(confirm.id, true);
                setConfirm(null);
              }}
            >
              Allow
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() => {
                confirmResponse(confirm.id, false);
                setConfirm(null);
              }}
            >
              Deny
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}

      <PanelSection title="Chat">
        <PanelSectionRow>
          <Focusable style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 260, overflowY: "auto" }}>
            {messages.map((m, i) => (
              <div
                key={i}
                style={{
                  alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                  background: m.role === "user" ? "#2a3550" : "#1b2030",
                  borderRadius: 8,
                  padding: "6px 8px",
                  fontSize: 13,
                  maxWidth: "90%",
                  whiteSpace: "pre-wrap",
                }}
              >
                {m.text}
              </div>
            ))}
          </Focusable>
        </PanelSectionRow>
        {activity && (
          <PanelSectionRow>
            <div style={{ fontSize: 11, opacity: 0.7 }}>{activity}</div>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <TextField label="Message" value={input} onChange={(e) => setInput(e.target.value)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={submit}>
            Send
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => stop()}>
            Stop
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={async () => {
              await clearHistory();
              setMessages([]);
            }}
          >
            Clear
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "Rune",
  titleView: <div className={staticClasses.Title}>Rune</div>,
  content: <Content />,
  icon: <FaHatWizard />,
  onDismount() {
    // Best-effort: nothing heavy runs while the panel is closed anyway.
  },
}));
