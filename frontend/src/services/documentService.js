/**
 * documentService.js
 *
 * Manages citizen verification document metadata via FastAPI `/documents` (Supabase PostgreSQL).
 * Scoped strictly to the authenticated user.
 */
import api from './api.js';

export async function getDocuments(verificationStatus = null) {
  const params = {};
  if (verificationStatus && verificationStatus !== 'all') {
    params.verification_status = verificationStatus;
  }
  const response = await api.get('/documents', { params });
  if (!Array.isArray(response?.data)) {
    throw new Error('Backend documents endpoint returned an invalid response.');
  }
  return response.data;
}

export async function saveDocumentMetadata({
  document_type,
  document_name,
  verification_status = 'pending',
  file_path = null,
  file_size = null,
  mime_type = null,
  metadata = null,
  document_id = null,
}) {
  const response = await api.post('/documents', {
    document_type,
    document_name,
    verification_status,
    file_path,
    file_size,
    mime_type,
    metadata,
    document_id,
  });
  return response.data;
}

export async function updateDocumentStatus(documentId, verificationStatus) {
  const response = await api.patch(`/documents/${encodeURIComponent(documentId)}`, {
    verification_status: verificationStatus,
  });
  return response.data;
}

export async function deleteDocument(documentId) {
  const response = await api.delete(`/documents/${encodeURIComponent(documentId)}`);
  return response.data;
}
