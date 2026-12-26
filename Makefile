.PHONY: test lint backend-test gateway-test web-test
test: backend-test gateway-test web-test
lint:
	cd backend && ruff check . && ruff format --check . && lint-imports
backend-test:
	cd backend && pytest
gateway-test:
	cd gateway && go test -race ./...
web-test:
	cd web && npm run typecheck && npm test
