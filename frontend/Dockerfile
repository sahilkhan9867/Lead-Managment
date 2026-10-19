FROM node:24-alpine

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . ./

# Vite's development server is used only for local development.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

