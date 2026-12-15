const mongoose = require('mongoose');

let dbConnected = false;

async function connectDB() {
  const uri = (process.env.MONGODB_URI || '').trim();
  if (!uri || uri.includes('<username>') || uri.includes('<cluster>')) {
    console.log('[DB] No valid MONGODB_URI configured -> using in-memory store (add MONGODB_URI in .env for MongoDB Atlas persistence).');
    dbConnected = false;
    return false;
  }

  try {
    await mongoose.connect(uri, { serverSelectionTimeoutMS: 5000 });
    dbConnected = true;
    console.log('[DB] Connected to MongoDB Atlas');
    return true;
  } catch (err) {
    console.warn(`[DB] MongoDB Atlas connection failed (${err.message}). Falling back to in-memory store.`);
    dbConnected = false;
    return false;
  }
}

function isDbConnected() {
  return dbConnected && mongoose.connection.readyState === 1;
}

module.exports = { connectDB, isDbConnected };
