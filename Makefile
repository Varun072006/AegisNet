# AegisNet Project Management

.PHONY: init help build run stop clean dev-backend dev-frontend cli-install

help:
	@echo "AegisNet v3 — Enterprise AI Control Plane"
	@echo "----------------------------------------"
	@echo "init          - Create .env with random secrets"
	@echo "build         - Build all Docker services"
	@echo "run           - Start all services with Docker Compose"
	@echo "stop          - Stop all Docker services"
	@echo "clean         - Remove Docker volumes and images"
	@echo "dev-backend   - Run Python backend locally (requires venv)"
	@echo "dev-frontend  - Run React frontend locally (requires node)"
	@echo "cli-install   - Install AegisNet CLI locally"

build: init
	docker compose build

run:
	docker compose up -d

stop:
	docker compose down

clean:
	docker compose down -v --rmi all

init:
	python scripts/init_env.py

dev-backend:
	cd backend && pip install -r requirements.txt && alembic upgrade head && uvicorn main:app --reload

dev-worker:
	cd backend && python worker.py

dev-frontend:
	cd frontend && npm install && npm run dev

cli-install:
	pip install -e ./cli
