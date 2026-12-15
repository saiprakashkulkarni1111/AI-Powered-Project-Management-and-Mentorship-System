const mongoose = require('mongoose');

const ProjectSchema = new mongoose.Schema(
  {
    name: { type: String, required: true, trim: true },
    description: { type: String, required: true, trim: true },
    techStack: { type: String, default: 'HTML/CSS/JS, Node.js, Express, MongoDB Atlas' },
    timeline: { type: String, default: '4 weeks' },
    teamSize: { type: Number, default: 3, min: 1 },
  },
  { timestamps: true }
);

module.exports = mongoose.model('Project', ProjectSchema);
