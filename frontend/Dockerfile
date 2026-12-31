# ----------------------------------------------------------------------
# Étape 1 : build de l'application React
# ----------------------------------------------------------------------
FROM node:20-alpine AS build

# URL de l'API injectée au build par CRA (par défaut : même origine /api).
ARG REACT_APP_API_URL=/api
ENV REACT_APP_API_URL=${REACT_APP_API_URL}
ENV CI=true

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# ----------------------------------------------------------------------
# Étape 2 : serveur Nginx non privilégié (port 8080)
# ----------------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
