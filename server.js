import express from "express";
import multer from "multer";
import path from "path";
import { fileURLToPath } from "url";
import { GoogleGenAI } from "@google/genai";
import { PRO_MARKET_ANALYST_PROMPT } from "./prompts/pro_market_analyst.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 8 * 1024 * 1024 },
});

const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY,
});

app.use(express.static(path.join(__dirname, "public")));

app.get("/health", (req, res) => {
  res.json({ ok: true, service: "marketlens-ai" });
});

app.post("/api/analyze", upload.single("chart"), async (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: "Chart image is required." });
    }

    const model = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
    const meta = [
      `Timeframe: ${req.body.timeframe || "Unknown"}`,
      `Market: ${req.body.market || "Unspecified"}`,
      `HTF Context: ${req.body.htfContext || "Not provided"}`,
      `Session/News Note: ${req.body.sessionNote || "Not provided"}`,
    ].join("\n");

    const response = await ai.models.generateContent({
      model,
      config: { temperature: 0.25 },
      contents: [
        { text: `${PRO_MARKET_ANALYST_PROMPT}\n\n${meta}` },
        {
          inlineData: {
            mimeType: req.file.mimetype,
            data: req.file.buffer.toString("base64"),
          },
        },
      ],
    });

    res.json({
      model,
      analysis: response.text || "কোনো রিপোর্ট তৈরি করা যায়নি।",
      disclaimer:
        "Educational probability only. Not financial advice or a guaranteed next-candle signal.",
    });
  } catch (err) {
    console.error("Analyze error:", err);
    res.status(500).json({
      error: "AI analysis failed. Check GEMINI_API_KEY and GEMINI_MODEL.",
    });
  }
});

const port = process.env.PORT || 10000;
app.listen(port, () => {
  console.log(`MarketLens running at http://localhost:${port}`);
});
