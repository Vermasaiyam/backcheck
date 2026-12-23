FROM node:24-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build
USER node
# Publish on 127.0.0.1 only, or set BACKCHECK_PASSWORD.
CMD ["node_modules/.bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
