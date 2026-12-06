import React, { useCallback, useEffect, useRef, useState } from 'react';
import { X, UploadCloud, AlertCircle, CheckCircle2 } from 'lucide-react';
import { uploadDocument } from '../services/documents';
import { Alert, AlertDescription } from './ui/alert';
import { Button } from './ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from './ui/dialog';
import { Label } from './ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from './ui/select';

interface UploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

const DEPARTMENTS = [
  'General',
  'Engineering',
  'HR',
  'Finance',
  'Legal',
  'Operations',
];
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt'];

export function UploadModal({ isOpen, onClose, onSuccess }: UploadModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [department, setDepartment] = useState('General');
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const uploadAbortRef = useRef<AbortController | null>(null);

  const handleClose = useCallback(() => {
    if (isUploading) {
      uploadAbortRef.current?.abort();
    }
    setSelectedFile(null);
    setDepartment('General');
    setError(null);
    setIsDragOver(false);
    onClose();
  }, [isUploading, onClose]);

  useEffect(() => {
    return () => {
      uploadAbortRef.current?.abort();
    };
  }, []);

  const handleFileChange = (file: File | undefined) => {
    if (!file) return;
    setError(null);

    const ext = '.' + (file.name.split('.').pop()?.toLowerCase() ?? '');
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setError(`Unsupported format. Allowed: ${ALLOWED_EXTENSIONS.join(', ')}`);
      return;
    }

    if (file.size === 0) {
      setError('Selected file is empty (0 bytes).');
      return;
    }

    if (file.size > 52_428_800) {
      setError('File exceeds maximum size of 50 MB.');
      return;
    }

    setSelectedFile(file);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setError('Please select a file to upload.');
      return;
    }

    const controller = new AbortController();
    uploadAbortRef.current = controller;
    setIsUploading(true);
    setError(null);

    try {
      await uploadDocument(selectedFile, department, controller.signal);
      setSelectedFile(null);
      setDepartment('General');
      onSuccess();
      onClose();
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return;
      }
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setIsUploading(false);
      uploadAbortRef.current = null;
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isUploading) handleClose();
      }}
    >
      <DialogContent className="max-w-lg p-6" showCloseButton={false}>
        <DialogHeader className="flex-row items-center justify-between border-b border-border pb-4">
          <DialogTitle id="upload-modal-title" className="text-lg font-bold">
            Upload Enterprise Document
          </DialogTitle>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label="Close upload dialog"
            onClick={handleClose}
            disabled={isUploading}
          >
            <X className="h-5 w-5" />
          </Button>
        </DialogHeader>

        {error && (
          <Alert
            variant="destructive"
            className="mt-4 flex items-center gap-2 p-3"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          {/* Accessible Dropzone */}
          <div
            role="button"
            tabIndex={0}
            aria-label="Select or drop a PDF, DOCX, or TXT document"
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragOver(true);
            }}
            onDragLeave={() => setIsDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragOver(false);
              handleFileChange(e.dataTransfer.files[0]);
            }}
            onClick={() => fileInputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors focus:border-emerald-500 focus:outline-none ${
              isDragOver
                ? 'border-emerald-500 bg-emerald-500/5'
                : 'border-slate-700 bg-slate-950/50 hover:border-slate-600'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.txt"
              className="hidden"
              onChange={(e) => handleFileChange(e.target.files?.[0])}
            />

            {selectedFile ? (
              <div className="flex items-center gap-3 text-emerald-400">
                <CheckCircle2 className="h-6 w-6" />
                <div className="text-left">
                  <p className="font-medium text-slate-200">
                    {selectedFile.name}
                  </p>
                  <p className="text-xs text-slate-500">
                    {(selectedFile.size / 1024).toFixed(1)} KB
                  </p>
                </div>
              </div>
            ) : (
              <>
                <UploadCloud className="h-10 w-10 text-slate-400" />
                <p className="mt-2 text-sm font-medium text-slate-300">
                  Click to select or drag &amp; drop document
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  PDF, DOCX, or TXT up to 50 MB
                </p>
              </>
            )}
          </div>

          {/* Department Select */}
          <div>
            <Label
              htmlFor="upload-department"
              className="text-xs font-semibold uppercase tracking-wider text-slate-400"
            >
              Department Tag
            </Label>
            <Select
              value={department}
              onValueChange={(value) => {
                if (value) setDepartment(value);
              }}
            >
              <SelectTrigger
                id="upload-department"
                className="mt-1.5 h-10 w-full"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {DEPARTMENTS.map((dept) => (
                  <SelectItem key={dept} value={dept}>
                    {dept}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={handleClose}
              disabled={isUploading}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isUploading || !selectedFile}>
              {isUploading ? (
                <>
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  <span>Ingesting...</span>
                </>
              ) : (
                'Upload & Ingest'
              )}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
