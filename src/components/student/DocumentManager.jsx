import React, { useState, useRef } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { formatLocalDateTime } from '../../utils/dateFormat';
import {
  FileText,
  Eye,
  MessageSquare,
  Download,
  UploadCloud,
  Trash2,
  Sparkles,
  Search,
  AlertCircle,
  CheckCircle2
} from 'lucide-react';
import { Badge } from '../common/Badge';

const UPLOAD_CATEGORIES = [
  'Research Paper',
  'Reference Document',
  'Mentor Instructions',
  'Project Documentation',
  'Supporting File'
];

export const DocumentManager = () => {
  const { documents = [], uploadFileDocument, setSelectedDocument, deleteDocument, project } = useApp();
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [downloadingId, setDownloadingId] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Upload metadata & search/filter
  const [uploadCategory, setUploadCategory] = useState('Research Paper');
  const [customTitle, setCustomTitle] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all'); // all | uploaded | generated

  const fileInputRef = useRef(null);

  const handleFileProcess = async (file) => {
    if (!file) return;
    setErrorMsg('');
    setSuccessMsg('');

    if (!project?.id) {
      setErrorMsg('Please select or create a project before uploading documents.');
      return;
    }

    setUploading(true);
    try {
      const saved = await uploadFileDocument({
        file,
        title: customTitle.trim() || file.name,
        category: uploadCategory,
        summary: `${uploadCategory} uploaded for ${project.title}.`,
        version: 'v1.0'
      });
      setCustomTitle('');
      setSuccessMsg(`Uploaded "${saved.name}" permanently to MongoDB GridFS.`);
    } catch (err) {
      setErrorMsg(err.message || 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer?.files && e.dataTransfer.files[0]) {
      handleFileProcess(e.dataTransfer.files[0]);
    }
  };

  const handleFileInputChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      handleFileProcess(e.target.files[0]);
      e.target.value = '';
    }
  };

  const handleDownload = async (doc) => {
    setErrorMsg('');
    setDownloadingId(doc.id);
    try {
      await api.downloadDocumentFile(doc.id, doc.name || 'document.pdf');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to download document.');
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDelete = async (doc) => {
    setErrorMsg('');
    try {
      await deleteDocument(doc.id);
      setSuccessMsg(`Deleted "${doc.name}" from repository.`);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete document.');
    }
  };

  const filteredDocs = documents.filter((doc) => {
    const src = (doc.document_source || 'uploaded').toLowerCase();
    if (sourceFilter !== 'all' && src !== sourceFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      return (
        (doc.name || '').toLowerCase().includes(q) ||
        (doc.title || '').toLowerCase().includes(q) ||
        (doc.category || '').toLowerCase().includes(q) ||
        (doc.summary || '').toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <div className="space-y-6">
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileInputChange}
        className="hidden"
        accept=".pdf,.docx,.doc,.txt,.tex,.md,.pptx,.csv,.png,.jpg,.jpeg"
      />

      {/* Upload Options & Dropzone */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Document Title (Optional — defaults to filename)
            </label>
            <input
              type="text"
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              placeholder="e.g. Base Reference Research Paper"
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>
          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Document Category
            </label>
            <select
              value={uploadCategory}
              onChange={(e) => setUploadCategory(e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
            >
              {UPLOAD_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          </div>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => !uploading && fileInputRef.current?.click()}
          className={`p-7 rounded-2xl border-2 border-dashed transition-all cursor-pointer text-center ${
            dragOver
              ? 'border-[#38BDF8] bg-[#38BDF8]/10'
              : 'border-white/[0.12] hover:border-white/[0.24] hover:bg-white/[0.02]'
          }`}
        >
          <div className="max-w-md mx-auto space-y-2.5">
            <div className="w-11 h-11 rounded-xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center mx-auto text-[#38BDF8]">
              <UploadCloud className="w-5 h-5" strokeWidth={1.5} />
            </div>
            <div>
              <h4 className="text-sm font-semibold text-[#F1F5F9]">
                {uploading
                  ? 'Uploading binary to MongoDB Atlas GridFS...'
                  : 'Drop project files here or click to browse'}
              </h4>
              <p className="text-xs text-[#94A3B8] mt-1">
                PDF, DOCX, TXT, LaTeX, MD, PPTX, CSV, PNG/JPG up to 16 MB. Stored permanently in MongoDB GridFS. Private uploads are never sent to external AI providers automatically.
              </p>
            </div>
            <button
              type="button"
              disabled={uploading}
              onClick={(e) => {
                e.stopPropagation();
                fileInputRef.current?.click();
              }}
              className="px-3.5 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-xs font-semibold text-[#00F2FE] border border-[#00F2FE]/30 transition-colors"
            >
              {uploading ? 'Uploading...' : 'Select Local File'}
            </button>
          </div>
        </div>

        {errorMsg && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}
      </div>

      {/* Document Repository Table */}
      <div className="glass-panel rounded-2xl overflow-hidden border-white/[0.08]">
        <div className="p-4 sm:p-5 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-[#F1F5F9]">
              Permanent Project Document Repository ({filteredDocs.length})
            </h3>
            <p className="text-xs text-[#94A3B8]">
              Manually uploaded references and automatically saved Feasibility, Scope, Synopsis, Methodology &amp; Progress reports
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-2.5 top-2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search documents..."
                className="text-xs pl-8 pr-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.1] focus:border-[#38BDF8] focus:outline-none"
              />
            </div>

            <div className="flex items-center p-0.5 rounded-lg bg-white/[0.03] border border-white/[0.08] text-[11px]">
              {[
                { id: 'all', label: 'All' },
                { id: 'uploaded', label: 'Uploaded' },
                { id: 'generated', label: 'Generated' }
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setSourceFilter(tab.id)}
                  className={`px-2.5 py-1 rounded-md transition-colors ${
                    sourceFilter === tab.id
                      ? 'bg-[#38BDF8]/20 text-[#38BDF8] font-semibold'
                      : 'text-[#94A3B8] hover:text-white'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {filteredDocs.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <FileText className="w-10 h-10 text-white/20 mx-auto" strokeWidth={1} />
            <h4 className="text-sm font-medium text-[#F1F5F9]">No matching documents found</h4>
            <p className="text-xs text-[#94A3B8] max-w-sm mx-auto">
              Upload research files above or run Feasibility, Scope, Synopsis, Methodology, and Progress generation from AI Project Blueprint.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-white/[0.02] text-[#94A3B8] border-b border-white/[0.06] font-mono-tabular">
                <tr>
                  <th className="py-3 px-4 font-medium">Document Title</th>
                  <th className="py-3 px-4 font-medium">Source &amp; Type</th>
                  <th className="py-3 px-4 font-medium">Version</th>
                  <th className="py-3 px-4 font-medium">Status</th>
                  <th className="py-3 px-4 font-medium">Annotations</th>
                  <th className="py-3 px-4 font-medium">Size</th>
                  <th className="py-3 px-4 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.04]">
                {filteredDocs.map((doc) => {
                  const annotationsCount = (doc.annotations || []).length;
                  const isGenerated = (doc.document_source || 'uploaded') === 'generated';

                  return (
                    <tr key={doc.id} className="hover:bg-white/[0.02] transition-colors group">
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-2.5">
                          {isGenerated ? (
                            <Sparkles className="w-4 h-4 text-[#F59E0B] shrink-0" />
                          ) : (
                            <FileText className="w-4 h-4 text-[#38BDF8] shrink-0" strokeWidth={1.5} />
                          )}
                          <div>
                            <span className="font-semibold text-[#F1F5F9] group-hover:text-[#38BDF8] transition-colors block">
                              {doc.title || doc.name}
                            </span>
                            <span className="text-[10px] text-[#94A3B8] font-mono-tabular">
                              {doc.name} • {doc.updatedAt ? formatLocalDateTime(doc.updatedAt, '') : ''}
                            </span>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <Badge variant={isGenerated ? 'amber' : 'glacier'} size="xs">
                            {isGenerated ? 'AI Generated' : 'Uploaded'}
                          </Badge>
                          <span className="text-[#CBD5E1] text-[11px]">{doc.category}</span>
                        </div>
                      </td>

                      <td className="py-3.5 px-4 font-mono-tabular">
                        <span className="px-1.5 py-0.5 rounded bg-white/[0.05] text-[#94A3B8] border border-white/[0.06]">
                          {doc.version}
                        </span>
                      </td>

                      <td className="py-3.5 px-4">
                        <Badge variant={doc.status === 'Approved' || doc.status === 'Generated' ? 'emerald' : 'slate'} size="xs">
                          {doc.status}
                        </Badge>
                      </td>

                      <td className="py-3.5 px-4 font-mono-tabular">
                        {annotationsCount > 0 ? (
                          <div className="flex items-center gap-1.5 text-xs text-[#38BDF8]">
                            <MessageSquare className="w-3.5 h-3.5" />
                            <span>{annotationsCount}</span>
                          </div>
                        ) : (
                          <span className="text-[#64748B]">—</span>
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
                            className="px-2.5 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[#F1F5F9] hover:text-[#38BDF8] border border-white/[0.08] inline-flex items-center gap-1"
                            title="View / Preview"
                          >
                            <Eye className="w-3.5 h-3.5" />
                            <span>View</span>
                          </button>

                          <button
                            type="button"
                            disabled={downloadingId === doc.id}
                            onClick={() => handleDownload(doc)}
                            className="px-2.5 py-1.5 rounded-lg bg-[#00F2FE]/10 hover:bg-[#00F2FE]/20 text-[#00F2FE] border border-[#00F2FE]/30 inline-flex items-center gap-1 disabled:opacity-50"
                            title="Download"
                          >
                            <Download className="w-3.5 h-3.5" />
                            <span>{downloadingId === doc.id ? '...' : 'Download'}</span>
                          </button>

                          {!doc.id.startsWith('auto_') && (
                            <button
                              type="button"
                              onClick={() => handleDelete(doc)}
                              title="Delete Document"
                              className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-rose-500/20 text-[#94A3B8] hover:text-rose-400 border border-white/[0.08]"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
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
