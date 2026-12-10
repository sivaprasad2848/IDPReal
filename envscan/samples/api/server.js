const express = require("express");
const { Pool } = require("pg");

const port = process.env.PORT || 3000;

const pool = new Pool({
  host: process.env.DB_HOST,
  port: Number(process.env.DB_PORT || 5432),
  database: process.env.DB_NAME,
  user: process.env.DB_USER,
  password: process.env.DB_PASSWORD,
});

const jwtSecret = process.env["JWT_SECRET"];
const { REDIS_URL, LOG_LEVEL = "info" } = process.env;

const app = express();
app.listen(port);