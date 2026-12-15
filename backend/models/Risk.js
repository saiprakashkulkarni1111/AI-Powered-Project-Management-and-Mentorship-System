const mongoose = require('mongoose');

const MitigationStepSchema = new mongoose.Schema(
  {
    text: { type: String, required: true },
    done: { type: Boolean, default: false },
  },
  { _id: false }
);

const RiskSchema = new mongoose.Schema(
  {
    projectId: { type: mongoose.Schema.Types.ObjectId, ref: 'Project', required: true, index: true },
    title: { type: String, required: true, trim: true },
    category: {
      type: String,
      enum: ['Technical', 'Security', 'Schedule', 'Resource', 'Architecture', 'Compliance'],
      default: 'Technical',
    },
    description: { type: String, required: true },
    likelihood: { type: Number, required: true, min: 1, max: 5 },
    impact: { type: Number, required: true, min: 1, max: 5 },
    score: { type: Number, required: true, min: 1, max: 25 },
    severity: { type: String, enum: ['Critical', 'High', 'Medium', 'Low'], required: true },
    status: { type: String, enum: ['open', 'mitigating', 'resolved'], default: 'open' },
    mitigations: { type: [MitigationStepSchema], default: [] },
    monitorNote: { type: String, default: '' },
    lastMonitoredAt: { type: Date, default: null },
  },
  { timestamps: true }
);

module.exports = mongoose.model('Risk', RiskSchema);
