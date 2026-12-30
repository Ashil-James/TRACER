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

## Video service

The frontend connects to FastAPI at `http://localhost:8000/api` by default. Set `VITE_API_BASE_URL` to override it. Upload requires an active camera.

Search matches keywords against detected events from completed videos. Investigations are stored in this browser. Run `node --test` from the frontend directory to test search and tracking.
