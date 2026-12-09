import React, { useState, useRef, useCallback } from 'react';
import {
  Upload,
  File,
  FileText,
  FileImage,
  X,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import './FileUpload.css';

function formatFileSize(bytes) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

function getFileIcon(fileName = '', mimeType = '') {
  const ext = fileName.split('.').pop()?.toLowerCase();
  if (mimeType.startsWith('image/') || ['png', 'jpg', 'jpeg', 'webp', 'svg', 'tiff'].includes(ext)) {
    return <FileImage size={24} className="file-icon-media" />;
  }
  if (mimeType.includes('pdf') || ext === 'pdf') {
    return <FileText size={24} className="file-icon-doc" />;
  }
  return <File size={24} className="file-icon-default" />;
}

export default function FileUpload({
  onFileSelect,
  accept = '.pdf,.png,.jpg,.jpeg,.tiff',
  maxSizeMB = 25,
  label = 'Upload Document',
  description = 'Drag & drop or browse from your device',
  file = null,
  onFileRemove = null,
  disabled = false,
  error: externalError = null,
  className = '',
}) {
  const [isDragging, setIsDragging] = useState(false);
  const [internalFile, setInternalFile] = useState(null);
  const [validationError, setValidationError] = useState(null);
  const fileInputRef = useRef(null);

  const currentFile = file || internalFile;
  const activeError = externalError || validationError;

  const validateFile = useCallback(
    (fileToTest) => {
      if (!fileToTest) return false;

      // 1. File size validation
      const maxBytes = maxSizeMB * 1024 * 1024;
      if (fileToTest.size > maxBytes) {
        setValidationError(
          `File size (${formatFileSize(fileToTest.size)}) exceeds the ${maxSizeMB}MB limit.`
        );
        return false;
      }

      // 2. File type validation
      if (accept) {
        const allowedList = accept
          .split(',')
          .map((item) => item.trim().toLowerCase());

        const fileName = fileToTest.name.toLowerCase();
        const fileType = (fileToTest.type || '').toLowerCase();

        const isAllowed = allowedList.some((allowed) => {
          if (allowed.startsWith('.')) {
            return fileName.endsWith(allowed);
          }
          if (allowed.endsWith('/*')) {
            const prefix = allowed.replace('/*', '');
            return fileType.startsWith(prefix);
          }
          return fileType === allowed;
        });

        if (!isAllowed) {
          setValidationError(`Unsupported file format. Allowed formats: ${accept}`);
          return false;
        }
      }

      setValidationError(null);
      return true;
    },
    [accept, maxSizeMB]
  );

  const handleFile = useCallback(
    (newFile) => {
      if (!newFile) return;

      if (validateFile(newFile)) {
        setInternalFile(newFile);
        if (onFileSelect) {
          onFileSelect(newFile);
        }
      } else {
        setInternalFile(null);
      }
    },
    [validateFile, onFileSelect]
  );

  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (disabled) return;
    setIsDragging(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    if (disabled) return;

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const handleInputChange = (e) => {
    if (e.target.files && e.target.files.length > 0) {
      handleFile(e.target.files[0]);
    }
  };

  const handleRemove = (e) => {
    e.stopPropagation();
    setInternalFile(null);
    setValidationError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
    if (onFileRemove) {
      onFileRemove();
    }
  };

  const handleClickBrowse = () => {
    if (disabled) return;
    fileInputRef.current?.click();
  };

  return (
    <div className={`file-upload-wrapper ${className}`}>
      {label && <label className="file-upload-label">{label}</label>}

      <input
        ref={fileInputRef}
        type="file"
        accept={accept}
        onChange={handleInputChange}
        disabled={disabled}
        className="file-upload-hidden-input"
        tabIndex={-1}
      />

      {!currentFile ? (
        // Dropzone area when no file selected
        <div
          className={`file-upload-dropzone ${isDragging ? 'is-dragging' : ''} ${
            disabled ? 'is-disabled' : ''
          } ${activeError ? 'has-error' : ''}`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={handleClickBrowse}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              handleClickBrowse();
            }
          }}
        >
          <div className="file-upload-icon-circle">
            <Upload size={22} className="file-upload-cloud-icon" />
          </div>

          <div className="file-upload-text">
            <p className="file-upload-primary-text">
              <span className="file-upload-highlight">Click to browse</span> or drag and drop
            </p>
            <p className="file-upload-secondary-text">{description}</p>
            <p className="file-upload-meta-text">Max file size: {maxSizeMB}MB</p>
          </div>
        </div>
      ) : (
        // File selected info card
        <div className="file-selected-card">
          <div className="file-selected-icon">
            {getFileIcon(currentFile.name, currentFile.type)}
          </div>

          <div className="file-selected-details">
            <span className="file-selected-name" title={currentFile.name}>
              {currentFile.name}
            </span>
            <div className="file-selected-meta">
              <span>{formatFileSize(currentFile.size)}</span>
              <span className="file-status-badge">
                <CheckCircle2 size={13} className="text-success" />
                <span>Ready to process</span>
              </span>
            </div>
          </div>

          {!disabled && (
            <button
              type="button"
              className="file-remove-btn"
              onClick={handleRemove}
              title="Remove file"
              aria-label="Remove file"
            >
              <X size={16} />
            </button>
          )}
        </div>
      )}

      {/* Error display */}
      {activeError && (
        <div className="file-upload-error-msg" role="alert">
          <AlertCircle size={15} />
          <span>{activeError}</span>
        </div>
      )}
    </div>
  );
}
