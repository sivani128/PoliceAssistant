# Public demo link (Render, free plan)

Demo only: test data, demo logins and free-tier AI. Never enter a real complaint.

## Deploy (about 15 minutes, once)

1. Sign in at https://dashboard.render.com with GitHub (no card needed for the free plan).
2. **New → Blueprint** → choose this repository → Render reads `render.yaml` and lists
   `policeassistant-api`, `policeassistant-web` and the database `policeassistant-db`.
3. When asked for **GROQ_API_KEY**, paste your Groq key. Leave **API_URL** empty for now. Click **Apply**.
4. Wait until `policeassistant-api` shows **Live** (first build takes 5–10 minutes). Copy its URL,
   e.g. `https://policeassistant-api-xxxx.onrender.com`.
5. Open **policeassistant-web → Environment** → set `API_URL` = that URL + `/api/v1`
   (e.g. `https://policeassistant-api-xxxx.onrender.com/api/v1`) → **Save, rebuild and deploy**.
6. Open the `policeassistant-web` URL. The sign-in page shows the demo login (officer1 / ChangeMe!2026dev).
   That `policeassistant-web` URL is your live link.

Check: `https://policeassistant-api-xxxx.onrender.com/ready` should return `"llm":"groq","stt":"groq"`.

## Keep it awake for 15 days

Free Render services go to sleep after 15 minutes without visitors and take about a minute to wake up.
To keep the demo responsive while it is being judged:

1. Create a free account at https://uptimerobot.com.
2. **Add New Monitor** → type **HTTP(s)** → URL `https://policeassistant-api-xxxx.onrender.com/health` → interval **5 minutes**.
3. Add a second monitor for the `policeassistant-web` URL, also every 5 minutes.
4. Put a reminder in your calendar for **15 December** to **pause both monitors**.

Limits to know:

* Render gives **750 free hours per month** per workspace. Two services awake all day use 48 hours a day,
  so 15 days in December uses 720 hours — just under the limit. Keep the database and these two services
  as the only free services in the workspace, and pause the monitors after 15 days.
* The free database **expires 30 days after it is created**, so it lasts the whole judging period.
* Render says free services are meant to sleep when idle; keeping them awake uses your free hours. For a link that
  never sleeps, switch both services to the paid **Starter** plan instead (no monitor needed).
* Anyone with the link can use your Groq key's free quota. Groq applies rate limits; if they are reached, recording
  shows an error until the limit resets.
