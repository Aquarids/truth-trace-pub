FROM node:24-alpine AS build

WORKDIR /app
COPY service/frontend/package*.json ./
RUN npm ci
COPY service/frontend/ ./
RUN npm run build

FROM nginx:alpine

COPY service/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
