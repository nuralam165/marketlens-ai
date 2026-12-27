// MarketLens AI backend — Node.js 18+
// API keys stay on the server. Never put them in index.html.
const express = require("express");
const multer = require("multer");
const path = require("path");

const app = express();
const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 8 * 1024 * 1024 } });
app.use(express.static(path.join(__dirname, "public")));

const SYSTEM_PROMPT = `You are an educational chart-reading tutor. Analyze only what is visibly supported by the supplied chart screenshot.
Explain: (1) visible candle body/wick observations, (2) apparent swing structure if enough candles are visible,
(3) possible support/resistance areas as approximate visual zones, (4) momentum clues and uncertainty,
(5) what additional context would be needed to improve the reading.
Do not forecast the next candle, provide bullish/bearish trade calls, entry/exit/expiry instructions, or recommend placing trades.
Do not invent volume, prices, indicators, or levels that cannot be read. State when labels or chart context are unclear.
Use concise headings and clearly distinguish observation from interpretation. This is educational, not financial advice.`;

function dataUrl(file) {
  return `data:${file.mimetype};base64,${file.buffer.toString("base64")}`;
}

async function askOpenAI(file, context) {
  if (!process.env.OPENAI_API_KEY) throw new Error("OPENAI_API_KEY is not configured in .env");
  const response = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: { "Authorization": `Bearer ${process.env.OPENAI_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: process.env.OPENAI_MODEL || "gpt-4.1-mini",
      input: [{
        role: "user",
        content: [
          { type: "input_text", text: `${SYSTEM_PROMPT}\n\nChart context: ${context}` },
          { type: "input_image", image_url: dataUrl(file), detail: "high" }
        ]
      }]
    })
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || "OpenAI request failed");
  const text = (data.output || []).flatMap(o => o.content || []).filter(c => c.type === "output_text").map(c => c.text).join("\n");
  return text || "The AI returned no readable text.";
}

async function askGemini(file, context) {
  if (!process.env.GEMINI_API_KEY) throw new Error("GEMINI_API_KEY is not configured in .env");
  const model = process.env.GEMINI_MODEL || "gemini-2.5-flash";
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${process.env.GEMINI_API_KEY}`;
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: SYSTEM_PROMPT }] },
      contents: [{ parts: [
        { text: `Chart context: ${context}` },
        { inline_data: { mime_type: file.mimetype, data: file.buffer.toString("base64") } }
      ] }],
      generationConfig: { temperature: 0.2 }
    })
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || "Gemini request failed");
  return data.candidates?.[0]?.content?.parts?.map(p => p.text || "").join("\n") || "The AI returned no readable text.";
}

app.post("/api/analyze", upload.single("chart"), async (req, res) => {
  try {
    if (!req.file) return res.status(400).json({ error: "Chart image is required." });
    if (!["image/png", "image/jpeg", "image/webp"].includes(req.file.mimetype))
      return res.status(400).json({ error: "Use PNG, JPEG, or WEBP." });
    const provider = req.body.provider;
    const context = `Timeframe: ${req.body.timeframe || "unspecified"}. Market label: ${req.body.asset || "not supplied"}.`;
    const analysis = provider === "openai"
      ? await askOpenAI(req.file, context)
      : provider === "gemini"
        ? await askGemini(req.file, context)
        : (() => { throw new Error("Choose Gemini or OpenAI."); })();
    res.json({ analysis });
  } catch (err) {
    console.error(err.message);
    res.status(500).json({ error: err.message });
  }
});

const port = process.env.PORT || 3000;
app.listen(port, () => console.log(`MarketLens running at http://localhost:${port}`));
