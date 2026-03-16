# Frontend

Main React/Vite workbench for the SDI stack.

## Stack

- React 18 + TypeScript
- Vite
- Tailwind CSS
- Recharts
- TanStack Table
- React Router
- Zustand

## Run

Start the Python backend first:

```powershell
python -m sdi serve --load-demo --port 8080
```

Then start the frontend in dev mode:

```powershell
cd frontend
npm install
npm run dev
```

Vite proxies `/api` and `/health` to `http://127.0.0.1:8080`.

To have the Python server serve the built frontend at `http://127.0.0.1:8080/`:

```powershell
cd frontend
npm run build
python -m sdi serve --load-demo --port 8080
```

## Pages

- `Dashboard` - overall training and benchmark status
- `Data Prep` - download, merge, build, assemble, split, audit, and inspect datasets
- `Training` - launch runs, compare artifacts, inspect real trainer loss curves
- `Evaluation` - run holdout eval, benchmarking, and readiness checks
- `Query Playground` - live decomposition and retrieval probing against the backend API
