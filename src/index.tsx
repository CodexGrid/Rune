import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  TextField,
  ToggleField,
  DropdownItem,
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
const setKey = callable<[string, string], { ok: boolean }>("set_key");
const setProvider = callable<[string, string?], { ok: boolean }>("set_provider");
const confirmResponse = callable<[string, boolean], void>("confirm_response");
const clearHistory = callable<[], { ok: boolean }>("clear_history");
const gameMode = callable<[], { ok: boolean }>("game_mode");
const fullStop = callable<[], { ok: boolean }>("full_stop");

type OrbState = "idle" | "thinking" | "speaking";
type Material = "plasma" | "nebula" | "fire" | "electric" | "void";
type Msg = { role: "user" | "assistant"; text: string };

// Material palette lifted from the original orb project's theme (cyan #5cc8ff
// accent family). {a,b} drive filaments/rings, c is the core highlight.
const MATERIALS: Record<Material, { a: string; b: string; c: string }> = {
  plasma:   { a: "#5cc8ff", b: "#8a5cff", c: "#bfe9ff" },
  nebula:   { a: "#ff5cf0", b: "#6a5cff", c: "#ffc4fb" },
  fire:     { a: "#ff8a3c", b: "#ff3c3c", c: "#ffd8a8" },
  electric: { a: "#7cffcf", b: "#38ffa0", c: "#d6fff0" },
  void:     { a: "#9a6cff", b: "#3a2a66", c: "#c9b6ff" },
};

const hexA = (h: string, a: number) => {
  const n = parseInt(h.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
};

// --- the orb ----------------------------------------------------------------
// Canvas2D (no WebGL / no shader compile). Perf guards, per the "performance is
// king" rule + ADR-004/008: ~30fps cap; the RAF loop is cancelled on unmount
// (which is when the QAM panel closes) and skips frames while the tab is hidden.
// "void" is the low-motion fallback if the APU ever needs it.
function Orb({ state, material }: { state: OrbState; material: Material }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef(state);
  const matRef = useRef(material);
  stateRef.current = state;
  matRef.current = material;

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const W = canvas.width, H = canvas.height, CX = W / 2, CY = H / 2;
    const N = matRef.current === "void" ? 10 : 18; // fewer particles on APU
    const parts = Array.from({ length: N }, () => ({
      ang: Math.random() * 6.283, rad: 40 + Math.random() * 30,
      sp: 0.004 + Math.random() * 0.01, sz: 1 + Math.random() * 1.6,
    }));
    let raf = 0, last = 0;

    const draw = (t: number) => {
      const m = MATERIALS[matRef.current];
      const s = stateRef.current;
      const fast = s === "thinking", speak = s === "speaking";
      const spin = t * (fast ? 0.0016 : 0.0006);
      const pulse = 1 + (speak ? 0.1 : 0.05) * Math.sin(t * (speak ? 0.01 : 0.004));
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      let g = ctx.createRadialGradient(CX, CY, 6, CX, CY, 70 * pulse);
      g.addColorStop(0, hexA(m.a, 0.5)); g.addColorStop(0.4, hexA(m.b, 0.16));
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(CX, CY, 70 * pulse, 0, 6.283); ctx.fill();

      const fils = fast ? 6 : 4;
      for (let k = 0; k < fils; k++) {
        ctx.beginPath();
        for (let i = 0; i <= 48; i++) {
          const a = (i / 48) * 6.283 + spin * (1 + k * 0.15) + k;
          const wob = Math.sin(a * 3 + t * (fast ? 0.02 : 0.008) + k) * (speak ? 6 : 4);
          const r = 26 + wob + k * 1.5;
          const x = CX + Math.cos(a) * r, y = CY + Math.sin(a) * r * 0.86;
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.strokeStyle = hexA(k % 2 ? m.a : m.b, 0.32); ctx.lineWidth = 1.2; ctx.stroke();
      }

      for (let r = 0; r < 2; r++) {
        const rr = 42 + r * 8, segs = 16, off = spin * (r ? -1.4 : 1.1) + r;
        for (let sg = 0; sg < segs; sg++) {
          if ((sg + r) % 3 === 0) continue;
          const a0 = off + (sg / segs) * 6.283;
          ctx.beginPath(); ctx.arc(CX, CY, rr, a0, a0 + (6.283 / segs) * 0.6);
          ctx.strokeStyle = hexA(m.a, r ? 0.22 : 0.42); ctx.lineWidth = r ? 1 : 1.6; ctx.stroke();
        }
      }

      parts.forEach((p) => {
        p.ang += p.sp * (fast ? 2.2 : 1);
        const x = CX + Math.cos(p.ang) * p.rad, y = CY + Math.sin(p.ang) * p.rad * 0.86;
        ctx.beginPath(); ctx.arc(x, y, p.sz * pulse, 0, 6.283); ctx.fillStyle = hexA(m.c, 0.9); ctx.fill();
      });

      let cg = ctx.createRadialGradient(CX, CY - 3, 0, CX, CY, 20 * pulse);
      cg.addColorStop(0, hexA(m.c, 0.95)); cg.addColorStop(0.5, hexA(m.a, 0.6));
      cg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = cg; ctx.beginPath(); ctx.arc(CX, CY, 20 * pulse, 0, 6.283); ctx.fill();
      ctx.globalCompositeOperation = "source-over";
    };

    const loop = (t: number) => {
      if (!document.hidden && t - last >= 33) { last = t; draw(t); }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf); // stop when the panel unmounts
  }, []);

  return (
    <div style={{ display: "flex", justifyContent: "center", padding: "8px 0 2px" }}>
      <canvas ref={ref} width={160} height={160} style={{ width: 100, height: 100 }} />
    </div>
  );
}

function Content() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [orb, setOrb] = useState<OrbState>("idle");
  const [material, setMaterial] = useState<Material>("plasma");
  const [activity, setActivity] = useState("");
  const [confirm, setConfirm] = useState<{ id: string; desc: string } | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [provider, setProviderState] = useState("claude");
  const [model, setModel] = useState("claude-opus-4-8");
  const [apiKey, setApiKey] = useState("");
  const [voice, setVoice] = useState(false);
  const [autoGame, setAutoGame] = useState(true);
  const streaming = useRef(false);

  const appendAssistant = (chunk: string) => {
    setMessages((prev) => {
      const next = [...prev];
      if (!next.length || next[next.length - 1].role !== "assistant" || !streaming.current) {
        next.push({ role: "assistant", text: chunk });
        streaming.current = true;
      } else {
        next[next.length - 1] = { role: "assistant", text: next[next.length - 1].text + chunk };
      }
      return next;
    });
  };

  useEffect(() => {
    const onText = (t: string) => { setOrb("speaking"); appendAssistant(t); };
    const onThinking = () => setOrb("thinking");
    const onTool = (name: string) => setActivity(`⚙ ${name}`);
    const onDone = () => { streaming.current = false; setOrb("idle"); setActivity(""); };
    const onError = (msg: string) => {
      streaming.current = false; setOrb("idle");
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
    setInput(""); setOrb("thinking"); streaming.current = false;
    const res = await send(text);
    if (!res.ok) setMessages((p) => [...p, { role: "assistant", text: `⚠ ${res.error || "busy"}` }]);
  };

  if (showSettings) {
    return (
      <>
        <PanelSection title="Settings">
          <PanelSectionRow>
            <DropdownItem
              label="AI Provider"
              rgOptions={[
                { data: "claude", label: "Claude" },
                { data: "codex", label: "Codex" },
                { data: "glm", label: "GLM" },
                { data: "local", label: "Local (Qwen3.5 4B)" },
              ]}
              selectedOption={provider}
              onChange={(o) => {
                setProviderState(o.data);
                const m = { claude: "claude-opus-4-8", codex: "gpt-5-codex", glm: "glm-4.6", local: "qwen3.5-4b" }[o.data as string]!;
                setModel(m); setProvider(o.data, m);
              }}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <TextField label="Model" value={model} onChange={(e) => setModel(e.target.value)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <TextField label="API Key" bIsPassword value={apiKey} onChange={(e) => setApiKey(e.target.value)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => { setKey(provider, apiKey); setApiKey(""); }}>
              Save key
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>

        <PanelSection title="Orb material">
          <PanelSectionRow>
            <DropdownItem
              label="Material"
              rgOptions={(Object.keys(MATERIALS) as Material[]).map((m) => ({ data: m, label: m[0].toUpperCase() + m.slice(1) }))}
              selectedOption={material}
              onChange={(o) => setMaterial(o.data as Material)}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <Orb state="idle" material={material} />
          </PanelSectionRow>
        </PanelSection>

        <PanelSection title="Voice & performance">
          <PanelSectionRow>
            <ToggleField label="Enable voice" description="Moonshine + Kokoro, push-to-talk" checked={voice} onChange={setVoice} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField label="Auto Game Mode" description="Dormant on game launch (instant re-summon)" checked={autoGame} onChange={setAutoGame} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => gameMode()}>Game Mode (dormant)</ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => fullStop()}>Full stop (unload)</ButtonItem>
          </PanelSectionRow>
        </PanelSection>

        <PanelSection>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => setShowSettings(false)}>← Back to chat</ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      </>
    );
  }

  return (
    <>
      <Orb state={orb} material={material} />
      <div style={{ textAlign: "center", font: "600 10px/1 'Oxanium',sans-serif", letterSpacing: "0.22em", textTransform: "uppercase", opacity: 0.5, marginBottom: 6 }}>
        {orb}
      </div>

      {confirm && (
        <PanelSection title="Confirm system change">
          <PanelSectionRow>
            <div style={{ fontSize: 12, fontFamily: "monospace", opacity: 0.9 }}>{confirm.desc}</div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => { confirmResponse(confirm.id, true); setConfirm(null); }}>Allow</ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => { confirmResponse(confirm.id, false); setConfirm(null); }}>Deny</ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}

      <PanelSection title="Chat">
        <PanelSectionRow>
          <Focusable style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 240, overflowY: "auto" }}>
            {messages.map((m, i) => (
              <div key={i} style={{
                alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                background: m.role === "user" ? "#213a5c" : "rgba(255,255,255,0.035)",
                borderLeft: m.role === "assistant" ? "2px solid #5cc8ff" : undefined,
                borderRadius: 10, padding: "6px 9px", fontSize: 13, maxWidth: "90%", whiteSpace: "pre-wrap",
              }}>{m.text}</div>
            ))}
          </Focusable>
        </PanelSectionRow>
        {activity && (
          <PanelSectionRow>
            <div style={{ fontSize: 11, fontFamily: "monospace", color: "#5cc8ff", opacity: 0.85 }}>{activity}</div>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <TextField label="Message" value={input} onChange={(e) => setInput(e.target.value)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={submit}>Send</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => stop()}>Stop</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setShowSettings(true)}>⚙ Settings</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={async () => { await clearHistory(); setMessages([]); }}>Clear</ButtonItem>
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
}));
