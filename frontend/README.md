# T.R.A.C.E.R. Frontend

React + Vite + Tailwind CSS + shadcn/ui frontend for **T.R.A.C.E.R. (Temporal Retrieval and Analysis of CCTV Evidence for Investigation & Reasoning)**.

> **Pre-recorded video workflow only:** Upload Recorded Videos → Process and Index → Ask Questions → Retrieve Matching Evidence → View Video Clips and Timestamps. No live CCTV streams or monitoring feeds are included.

## Run Locally

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Production Build

```bash
npm run build
npm run preview
```

## Connecting the FastAPI Backend Later

Backend endpoints and response schemas are not finalized yet. By default, the app uses separated mock data from `src/data/mockData.js`.

1. Copy `.env.example` to `.env`:
   ```env
   VITE_API_BASE_URL=http://localhost:8000/api/v1
   VITE_USE_MOCK_DATA=false
   ```
2. Update the proposed endpoint paths in `src/services/endpoints.js` once the FastAPI contract is finalized.
3. Adjust request/response mappings inside the dedicated service files:
   - `src/services/apiClient.js` — Shared Axios instance & error handling
   - `src/services/videosService.js` — Video upload, list, details, delete
   - `src/services/investigationsService.js` — Natural-language queries & chat history
   - `src/services/evidenceService.js` — Indexed evidence retrieval
   - `src/services/settingsService.js` — Backend health check

Mock data mode can also be toggled at runtime in the **Settings** page.
