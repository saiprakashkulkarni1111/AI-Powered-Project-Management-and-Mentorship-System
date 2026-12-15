const path = require('path');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });
const express = require('express');
const cors = require('cors');
const { connectDB } = require('./config/db');
const apiRoutes = require('./routes/api');

const app = express();
const PORT = process.env.PORT || 3000;
const FRONTEND_DIR = path.join(__dirname, '..', 'frontend');

app.use(cors());
app.use(express.json({ limit: '1mb' }));
app.use(express.static(FRONTEND_DIR));

app.use('/api', apiRoutes);

app.get('*', (req, res) => {
  res.sendFile(path.join(FRONTEND_DIR, 'index.html'));
});

async function start() {
  await connectDB();
  app.listen(PORT, () => {
    console.log(`[Server] Dual-Agent Platform running at http://localhost:${PORT}`);
  });
}

start();
