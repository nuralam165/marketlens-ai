# MarketLens AI — Single Timeframe

## Requirements
- Node.js 18 or newer
- A Gemini API key and/or OpenAI API key

## Setup
1. Extract this ZIP.
2. Open a terminal in this folder.
3. Run: `npm install`
4. Copy `.env.example` to `.env`.
5. Add your own Gemini and/or OpenAI API key to `.env`.
6. Run: `npm start`
7. Open `http://localhost:3000` in your browser.

## Notes
- Select one timeframe and upload one PNG/JPEG/WEBP chart screenshot.
- Select Gemini or OpenAI in the page.
- API keys are read by the backend, not exposed to the browser.
- Do not share your `.env` file or API keys.
- The AI prompt is limited to educational chart-reading observations. It does not issue trading signals or trade recommendations.
- API usage may incur charges according to the provider's pricing and account terms.
