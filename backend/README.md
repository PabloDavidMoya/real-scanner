# Backend

API Flask de real-scanner.

## Correr en local

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows
pip install -r requirements.txt
python app.py                 # http://localhost:5000/api/salud
```

## Variables de entorno

| Variable | Descripción | Por defecto |
|---|---|---|
| `CORS_ORIGINS` | Orígenes permitidos, separados por coma | `http://localhost:4200` |

## Producción

```bash
gunicorn app:app
```
