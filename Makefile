# IndusKB 常用任务
# 用法：make <target>    （Windows Git Bash / Linux / macOS）

SHELL := /bin/bash
PY := ../.venv311/Scripts/python.exe
ifeq ($(OS),Windows_NT)
PY := $(realpath .venv311/Scripts/python.exe)
endif

.PHONY: help test test-agent test-backend test-frontend check-alerts build build-backend build-frontend up down logs ps monitoring

help:
	@echo "test            运行全部测试（agent pytest + backend go test + frontend tsc）"
	@echo "test-agent      运行 Python agent 测试"
	@echo "test-backend    运行 Go 后端测试"
	@echo "test-frontend   前端类型检查"
	@echo "check-alerts    校验 Prometheus 告警规则引用的指标均存在"
	@echo "build           构建后端二进制与前端产物"
	@echo "up              docker compose 启动全栈（6 服务）"
	@echo "monitoring      启动全栈并附加 Prometheus（7 服务）"
	@echo "down            停止全栈"
	@echo "logs            跟随查看日志"

test: test-agent test-backend test-frontend
	@echo "== all tests passed =="

test-agent:
	cd agent && $(PY) -m pytest tests/ -q

test-backend:
	cd backend && go test ./...

test-frontend:
	cd frontend && npx tsc --noEmit

# 告警规则引用了不存在的指标时会永久沉默（比没有告警更危险），
# 因此把「规则 ↔ 指标定义」一致性纳入常规检查。
check-alerts:
	$(PY) scripts/check_alerts.py

build: build-backend build-frontend

build-backend:
	cd backend && CGO_ENABLED=0 go build -o bin/server ./cmd/server

build-frontend:
	cd frontend && npm run build

up:
	docker compose -f deploy/docker-compose.yml up -d --build

monitoring:
	docker compose -f deploy/docker-compose.yml --profile monitoring up -d --build

down:
	docker compose -f deploy/docker-compose.yml down

logs:
	docker compose -f deploy/docker-compose.yml logs -f

ps:
	docker compose -f deploy/docker-compose.yml ps
