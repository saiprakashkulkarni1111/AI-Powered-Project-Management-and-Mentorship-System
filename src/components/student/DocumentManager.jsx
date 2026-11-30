import React, { useState, useRef } from 'react';
import { useApp } from '../../context/AppContext';
import { 
  FileUp, 
  FileText, 
  Eye, 
  MessageSquare, 
  CheckCircle2, 
  Clock, 
  Download,
  UploadCloud,
  FileCode,
  Trash2,
  Sparkles
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const DocumentManager = () => {
  const { documents = [], uploadDocument, setSelectedDocument, deleteDocument, project } = useApp();
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);

  const handleFileProcess = (file) => {
    if (!file) return;
    setUploading(true);
    const sizeStr = file.size > 1024 * 1024 
      ? `${(file.size / (1024 * 1024)).toFixed(1)} MB` 
      : `${Math.max(1, Math.round(file.size / 1024))} KB`;

    const reader = new FileReader();
    reader.onload = (event) => {
      const content = event.target.result;
      const preview = typeof content === 'string' ? content.slice(0, 600) : `Document binary deliverable: ${file.name}`;
      uploadDocument({
        name: file.name,
        category: file.name.endsWith('.pdf') ? "Technical Report" : "Research Deliverable",
        size: sizeStr,
        version: "v1.0",
        summary: `Academic deliverable submitted for ${project?.title || 'Capstone'}.`,
        contentPreview: preview
      });
      setUploading(false);
    };
    reader.onerror = () => {
      uploadDocument({
        name: file.name,
        category: "Research Deliverable",
        size: sizeStr,
        version: "v1.0",
        summary: `Academic deliverable submitted for ${project?.title || 'Capstone'}.`,
        contentPreview: `File ${file.name} registered for mentor review.`
      });
      setUploading(false);
    };

    if (file.type.includes('text') || file.name.endsWith('.tex') || file.name.endsWith('.md')) {
      reader.readAsText(file);
    } else {
      reader.readAsArrayBuffer(file);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer?.files && e.dataTransfer.files[0]) {
      handleFileProcess(e.dataTransfer.files[0]);
    } else {
      // Fallback deliverable demo
      setUploading(true);
      setTimeout(() => {
        uploadDocument({
          name: "System_Architecture_Diagram_v1.0.pdf",
          category: "System Architecture",
          size: "2.4 MB",
          version: "v1.0",
          summary: "Component interaction topology and distributed data flow specification.",
          contentPreview: `SECTION 1: HIGH-LEVEL ARCHITECTURE SPECIFICATION\n\nModules: React Frontend, Flask Gateway, MongoDB Atlas Shards, Gemini GenAI Node\nThroughput SLA: < 250ms p99\nAudit Compliance: Immutable logging active`
        });
        setUploading(false);
      }, 600);
    }
  };

  const handleFileInputChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      handleFileProcess(e.target.files[0]);
      e.target.value = '';
    }
  };

  return (
    <div className="space-y-6">
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileInputChange}
        className="hidden"
        accept=".pdf,.docx,.doc,.txt,.tex,.md,.pptx"
      />

      {/* Upload Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => {
          if (!uploading && fileInputRef.current) {
            fileInputRef.current.click();
          }
        }}
        className={`p-8 rounded-2xl border-2 border-dashed transition-all cursor-pointer text-center glass-panel ${
          dragOver 
            ? 'border-[#38BDF8] bg-[#38BDF8]/10' 
            : 'border-white/[0.12] hover:border-white/[0.24] hover:bg-white/[0.02]'
        }`}
      >
        <div className="max-w-md mx-auto space-y-3">
          <div className="w-12 h-12 rounded-xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center mx-auto text-[#38BDF8]">
            <UploadCloud className="w-6 h-6" strokeWidth={1.5} />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-[#F1F5F9]">
              {uploading ? "Parsing and committing deliverable to MongoDB Atlas..." : "Drop research deliverables or papers here"}
            </h4>
            <p className="text-xs text-[#94A3B8] mt-1">
              Supports PDF, DOCX, LaTeX .tex, PPTX up to 100MB. Persisted directly to Atlas database collection.
            </p>
          </div>
          <button
            type="button"
            disabled={uploading}
            onClick={(e) => {
              e.stopPropagation();
              if (fileInputRef.current) fileInputRef.current.click();
            }}
            className="px-3.5 py-1.5 rounded-lg bg-white/[0.06] hover:bg-white/[0.1] text-xs font-medium text-[#F1F5F9] border border-white/[0.08] transition-colors"
          >
            Browse Local File
          </button>
        </div>
      </div>

      {/* Documents Table / Grid */}
      <div className="glass-panel rounded-2xl overflow-hidden border-white/[0.08]">
        <div className="p-4 sm:p-5 border-b border-white/[0.06] flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-[#F1F5F9]">
              Document Repository & Deliverables
            </h3>
            <p className="text-xs text-[#94A3B8]">
              Peer-reviewed technical deliverables and AI feasibility reports backed by MongoDB Atlas
            </p>
          </div>
          <span className="text-xs font-mono-tabular text-[#94A3B8]">
            {documents.length} deliverables tracked
          </span>
        </div>

        {documents.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <FileText className="w-10 h-10 text-white/20 mx-auto" strokeWidth={1} />
            <h4 className="text-sm font-medium text-[#F1F5F9]">No deliverables submitted for this project yet</h4>
            <p className="text-xs text-[#94A3B8] max-w-sm mx-auto">
              Run Feasibility Analysis on your Project Blueprint to automatically surface verified reports, or click above to upload drafts.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-white/[0.02] text-[#94A3B8] border-b border-white/[0.06] font-mono-tabular">
                <tr>
                  <th className="py-3 px-4 font-medium">Document Name</th>
                  <th className="py-3 px-4 font-medium">Category</th>
                  <th className="py-3 px-4 font-medium">Version</th>
                  <th className="py-3 px-4 font-medium">Status</th>
                  <th className="py-3 px-4 font-medium">Annotations</th>
                  <th className="py-3 px-4 font-medium">Size</th>
                  <th className="py-3 px-4 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.04]">
                {documents.map((doc) => {
                  const annotationsCount = (doc.annotations || []).length;
                  const unresolvedCount = (doc.annotations || []).filter((a) => !a.resolved).length;
                  const isFeasReport = doc.category === "Feasibility report";

                  return (
                    <tr 
                      key={doc.id}
                      className={`hover:bg-white/[0.02] transition-colors group ${
                        isFeasReport ? 'bg-[#38BDF8]/[0.03]' : ''
                      }`}
                    >
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-2.5">
                          {isFeasReport ? (
                            <Sparkles className="w-4 h-4 text-[#F59E0B] shrink-0" />
                          ) : (
                            <FileText className="w-4 h-4 text-[#38BDF8] shrink-0" strokeWidth={1.5} />
                          )}
                          <div>
                            <span className="font-semibold text-[#F1F5F9] group-hover:text-[#38BDF8] transition-colors">
                              {doc.name}
                            </span>
                            <span className="block text-[10px] text-[#94A3B8] font-mono-tabular">
                              by {doc.author} • {doc.updatedAt ? new Date(doc.updatedAt).toLocaleDateString() : 'Recent'}
                            </span>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <span className={`px-2 py-0.5 rounded text-[11px] ${
                          isFeasReport 
                            ? 'bg-[#38BDF8]/20 text-[#38BDF8] border border-[#38BDF8]/40' 
                            : 'text-[#94A3B8]'
                        }`}>
                          {doc.category}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 font-mono-tabular">
                        <span className="px-1.5 py-0.5 rounded bg-white/[0.05] text-[#94A3B8] border border-white/[0.06]">
                          {doc.version}
                        </span>
                      </td>

                      <td className="py-3.5 px-4">
                        <Badge 
                          variant={doc.status === 'Approved' ? 'emerald' : 'amber'} 
                          size="xs"
                        >
                          {doc.status}
                        </Badge>
                      </td>

                      <td className="py-3.5 px-4 font-mono-tabular">
                        {annotationsCount > 0 ? (
                          <div className="flex items-center gap-1.5 text-xs text-[#38BDF8]">
                            <MessageSquare className="w-3.5 h-3.5" strokeWidth={1.5} />
                            <span>{annotationsCount} comments</span>
                            {unresolvedCount > 0 && (
                              <span className="text-[10px] text-[#F59E0B]">({unresolvedCount} open)</span>
                            )}
                          </div>
                        ) : (
                          <span className="text-[#94A3B8] text-[11px]">—</span>
                        )}
                      </td>

                      <td className="py-3.5 px-4 font-mono-tabular text-[#94A3B8]">
                        {doc.size}
                      </td>

                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedDocument(doc)}
                            className="px-3 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[#F1F5F9] hover:text-[#38BDF8] border border-white/[0.08] inline-flex items-center gap-1.5 transition-colors"
                          >
                            <Eye className="w-3.5 h-3.5" strokeWidth={1.5} />
                            <span>Inspect</span>
                          </button>
                          {deleteDocument && !isFeasReport && (
                            <button
                              type="button"
                              onClick={() => deleteDocument(doc.id)}
                              title="Delete Deliverable"
                              className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-rose-500/20 text-[#94A3B8] hover:text-rose-400 border border-white/[0.08] transition-colors"
                            >
                              <Trash2 className="w-3.5 h-3.5" strokeWidth={1.5} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
