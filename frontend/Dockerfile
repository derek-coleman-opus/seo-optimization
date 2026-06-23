# Frontend image — runs the Vite dev server so its API proxy (VITE_API_BASE) works
# against the api service. For a production deploy, build static assets and serve via
# a CDN/nginx with VITE_API_BASE baked in.
FROM node:22-alpine

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
