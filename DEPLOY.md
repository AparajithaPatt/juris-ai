# Deploying JURIS.AI

A single free Render web service serves the chat page and the API at one URL. You don't need a database, and you don't need a separate frontend host.

Total time: about 15 minutes, most of it waiting for the first build.

## 1. Put the code on GitHub

1. On GitHub, click **New repository**. Name it `juris-ai`, set it to **Public**, and **don't** tick "Add a README" (the repo already has one). Click **Create repository**.
2. Unzip `juris-ai.zip`, open the `juris-ai` folder in VS Code, and run this in the terminal (PowerShell):

   ```powershell
   git status                    # should say: On branch main, nothing to commit
   git remote add origin https://github.com/<your-username>/juris-ai.git
   git push -u origin main
   ```

3. On the repo page, click the ⚙ next to **About** and add:
   - Description: `Plain-language answers about India's Consumer Protection Act, 2019, with a citation to the exact section. Hybrid RAG (BM25 + embeddings) + LLM, FastAPI.`
   - Topics: `rag`, `legal-tech`, `llm`, `fastapi`, `nlp`, `india`, `consumer-protection`

## 2. Deploy on Render

1. Go to [dashboard.render.com](https://dashboard.render.com) and click **New + → Blueprint**.
2. Connect GitHub if Render asks, then pick the `juris-ai` repo. Render reads `render.yaml` and shows one service, **juris-ai**.
3. Render asks for **OPENAI_API_KEY**:
   - If you have an AI key (see step 4), paste it.
   - If not, **leave it empty**. The app runs in search mode, and you can add the key later.
4. Click **Apply**. The first build takes 5–8 minutes. When the service shows **Live**, open its URL (for example `https://juris-ai.onrender.com`).
5. Check it's working: `https://<your-url>/api/health` should show `"status":"ok"` and `"act_sections":107`.

## 3. Turn on AI answers (any time)

The app works with any OpenAI-compatible API. On Render, open the **juris-ai** service, go to **Environment**, change the values, and click **Save changes** (it redeploys automatically).

**Option A: Groq** (the default settings)
1. Create a key at [console.groq.com/keys](https://console.groq.com/keys).
2. Set `OPENAI_API_KEY` to the key. Leave `OPENAI_BASE_URL` and `LLM_MODELS` as they are.
3. Optional: in Groq, go to Settings → Data Controls and turn on zero data retention.

**Option B: Google AI Studio (Gemini)**, if the Groq login still fails. You can sign in with your Google account.
1. Create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
2. Set:
   - `OPENAI_API_KEY` = your Gemini key
   - `OPENAI_BASE_URL` = `https://generativelanguage.googleapis.com/v1beta/openai`
   - `LLM_MODELS` = the name of a current **Flash** model from the model list in AI Studio (for example `gemini-…-flash`)

After the redeploy, the status pill in the app changes from **Search mode** to **AI answers**, and a language picker appears.

## 4. Optional: avoid the 1-minute wake-up

Free Render services sleep after 15 minutes without traffic. To keep the service awake during the day:

1. On GitHub, open the repo and go to **Settings → Secrets and variables → Actions → Variables → New repository variable**.
2. Set the name to `JURIS_URL` and the value to your Render URL, with no trailing slash.
3. The **Keep alive** workflow pings `/api/health` every 14 minutes between 07:30 and 00:00 IST.

**Watch your free hours.** Render's 750 free instance hours a month are shared by every free service in your account. Pupil runs there too, so if keep-alive is on for both apps you'll go over the limit (2 × ~17 h/day ≈ 1,050 h). Turn keep-alive on for only one app at a time: the one you're about to show someone.

## 5. After it's live

- Put the live URL at the top of `README.md` (replace `https://<your-app>.onrender.com`), and add it to the GitHub **About** box.
- Take a screenshot of a real AI answer and replace `docs/screenshot-welcome.png` if you like.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build fails at `pip install` | Open the build log. Usually it's a temporary network error, so click **Manual Deploy → Deploy latest commit**. |
| Log says "embedding model download failed" | The app still works, using keyword search only. Redeploy later to get hybrid search. |
| Status shows Search mode after adding a key | Check `OPENAI_API_KEY` has no spaces. Then check the Render logs for `LLM call failed: … HTTP 401` (wrong key) or `HTTP 404` (wrong model name in `LLM_MODELS`). |
| "The AI model is busy right now" | That model hit a free-tier rate limit. JURIS falls back to search mode for that message and tries again a minute later. |
