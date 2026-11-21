# ---- Etape 1 : build de l'application React (Vite) ----
FROM node:22-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Adresses des services vues PAR LE NAVIGATEUR (injectees au moment du build)
ARG VITE_COLLECTION_URL=http://localhost:8001
ARG VITE_ANALYSIS_URL=http://localhost:8002
ARG VITE_ALERT_URL=http://localhost:8003
ENV VITE_COLLECTION_URL=$VITE_COLLECTION_URL \
    VITE_ANALYSIS_URL=$VITE_ANALYSIS_URL \
    VITE_ALERT_URL=$VITE_ALERT_URL

RUN npm run build

# ---- Etape 2 : serveur web nginx qui sert uniquement le dossier dist ----
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80