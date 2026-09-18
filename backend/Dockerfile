# IndusKB Go 后端网关：多阶段构建
FROM golang:1.27-alpine AS builder
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -ldflags="-s -w" -o /out/server ./cmd/server

FROM alpine:3.20
RUN adduser -D -u 10001 app && apk add --no-cache ca-certificates tzdata wget
WORKDIR /app
COPY --from=builder /out/server /app/server
COPY migrations /app/migrations
# 上传目录与 agent 共享同一命名卷。容器以非 root（uid 10001）运行，
# 而命名卷首次挂载到镜像中不存在的路径时会由 Docker 建成 root:root，
# 使 os.MkdirAll(uploadDir) 因权限不足失败、文档上传接口直接 500。
# 预建目录并授予 app 用户，保证首次挂载即可写。
RUN mkdir -p /data/agent-data/uploads && chown -R app:app /data/agent-data
USER app
EXPOSE 8000
ENTRYPOINT ["/app/server"]
