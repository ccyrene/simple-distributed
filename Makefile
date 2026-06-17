.PHONY: up down logs api frontend worker clean

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

api:
	docker compose logs -f api

worker:
	docker compose logs -f worker

frontend:
	docker compose logs -f frontend

clean:
	docker compose down -v
