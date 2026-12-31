import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, LoaderCircle, Trash2, X } from 'lucide-react';
import { useApp } from '../../context/AppContext';

export const ProjectDeleteModal = ({ project, onClose }) => {
  const { deleteProject } = useApp();
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');
  if (!project) return null;

  const confirmDeletion = async () => {
    setDeleting(true);
    setError('');
    try {
      await deleteProject(project.id);
      onClose();
    } catch (deleteError) {
      setError(deleteError.message);
    } finally {
      setDeleting(false);
    }
  };

  return createPortal(
    <AnimatePresence>
      {project && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[90] !m-0 flex items-center justify-center bg-black/75 p-4 backdrop-blur-md"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !deleting) onClose();
          }}
        >
          <motion.section
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="delete-project-title"
            aria-describedby="delete-project-description"
            initial={{ opacity: 0, y: 12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.98 }}
            className="glass-modal w-full max-w-md overflow-hidden rounded-2xl border border-[#FF007F]/25 shadow-2xl"
          >
            <div className="flex items-start gap-3 p-5">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#FF007F]/25 bg-[#FF007F]/10 text-[#FF4D9D]">
                <AlertTriangle className="h-5 w-5" />
              </span>
              <div className="min-w-0 flex-1">
                <h2 id="delete-project-title" className="text-sm font-semibold text-white">
                  Delete this project?
                </h2>
                <p className="mt-1 break-words text-xs font-medium text-[#FF9FC7]">
                  {project.title}
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                disabled={deleting}
                className="rounded-lg p-1.5 text-[#94A3B8] hover:bg-white/[0.06] hover:text-white disabled:opacity-50"
                aria-label="Close deletion confirmation"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="px-5 pb-5">
              <p id="delete-project-description" className="text-xs leading-relaxed text-[#CBD5E1]">
                This permanently removes the project, its check-ins, and all generated documents.
                This action cannot be undone.
              </p>
              {error && <p role="alert" className="mt-3 text-xs text-[#F43F5E]">{error}</p>}
            </div>

            <div className="flex justify-end gap-2 border-t border-white/[0.08] bg-white/[0.015] px-5 py-4">
              <button
                type="button"
                onClick={onClose}
                disabled={deleting}
                className="rounded-xl border border-white/[0.1] px-4 py-2 text-xs text-[#CBD5E1] hover:bg-white/[0.05] disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDeletion}
                disabled={deleting}
                className="inline-flex items-center gap-2 rounded-xl border border-[#FF007F]/50 bg-[#FF007F]/15 px-4 py-2 text-xs font-semibold text-[#FF4D9D] hover:bg-[#FF007F]/25 disabled:opacity-50"
              >
                {deleting ? (
                  <LoaderCircle className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Trash2 className="h-3.5 w-3.5" />
                )}
                {deleting ? 'Deleting…' : 'Delete project'}
              </button>
            </div>
          </motion.section>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body
  );
};
