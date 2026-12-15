const mongoose = require('mongoose');

const MessageSchema = new mongoose.Schema(
  {
    projectId: { type: mongoose.Schema.Types.ObjectId, ref: 'Project', required: true, index: true },
    role: { type: String, enum: ['user', 'mentor'], required: true },
    content: { type: String, required: true },
    nextSteps: { type: [String], default: [] },
    engine: { type: String, default: 'local' },
  },
  { timestamps: true }
);

module.exports = mongoose.model('Message', MessageSchema);
