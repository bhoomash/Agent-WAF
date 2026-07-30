# syntax=docker/dockerfile:1
#
# NOTE: this image is built with the *repository root* as the build context
# (see docker-compose.yml: `context: .`, `dockerfile: frontend/Dockerfile`)
# so that the shared nginx config under docker/nginx/ can be copied in below.

########################
# Stage 1: builder
########################
FROM node:20-alpine AS builder

WORKDIR /build

# Install deps first for better layer caching.
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/. .

# VITE_API_BASE_URL is baked into the static bundle at build time.
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build

########################
# Stage 2: runtime
########################
FROM nginx:1.27-alpine AS runtime

RUN apk add --no-cache curl \
    && rm -rf /usr/share/nginx/html/*

COPY --from=builder /build/dist /usr/share/nginx/html
COPY docker/nginx/frontend.conf /etc/nginx/conf.d/default.conf

# nginx:alpine already runs its worker processes as the unprivileged
# "nginx" user; the master process needs root only to bind port 80,
# which is standard for the official image.

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
