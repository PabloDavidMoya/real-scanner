"""API de real-scanner: demo de barrido de propiedades."""
import os

from flask import Flask, jsonify
from flask_cors import CORS


def create_app() -> Flask:
    app = Flask(__name__)

    # Orígenes permitidos (separados por coma). En producción: el dominio de GitHub Pages.
    origenes = os.environ.get("CORS_ORIGINS", "http://localhost:4200")
    CORS(app, origins=[o.strip() for o in origenes.split(",") if o.strip()])

    @app.get("/api/salud")
    def salud():
        return jsonify(estado="ok")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
