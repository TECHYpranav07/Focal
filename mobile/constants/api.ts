import { Platform } from 'react-native';

// Android emulator uses 10.0.2.2 to reach host machine localhost
// iOS simulator / web uses localhost directly
const getBaseUrl = (): string => {
  if (Platform.OS === 'android') {
    return 'http://10.0.2.2:7860';
  }
  return 'http://localhost:7860';
};

export const API_CONFIG = {
  BASE_URL: process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '') || getBaseUrl(),
  TIMEOUT: 30000,
  UPLOAD_TIMEOUT: 120000,
  ENDPOINTS: {
    // Auth
    LOGIN: '/api/v1/auth/login',
    REGISTER: '/api/v1/auth/register',
    ME: '/api/v1/auth/me',
    REFRESH: '/api/v1/auth/refresh',

    // Events
    EVENTS: '/api/v1/events',
    EVENT_DETAIL: (id: string) => `/api/v1/events/${id}`,
    EVENT_JOIN: '/api/v1/events/join',
    EVENT_MEMBERS: (id: string) => `/api/v1/events/${id}/members`,
    EVENT_PROCESS: (id: string) => `/api/v1/events/${id}/process`,

    // Photos
    UPLOAD_PHOTOS: (eventId: string) => `/api/v1/events/${eventId}/photos`,
    UPLOAD_SELFIES: (eventId: string) => `/api/v1/events/${eventId}/selfies`,
    GALLERY: (eventId: string) => `/api/v1/events/${eventId}/gallery`,
    PHOTO_DOWNLOAD: (photoId: string) => `/api/v1/photos/${photoId}/download`,

    // Processing
    PROCESSING_STATUS: (eventId: string) => `/api/v1/events/${eventId}/process/status`,
  },
} as const;

export const QUERY_KEYS = {
  user: ['user'] as const,
  events: ['events'] as const,
  event: (id: string) => ['event', id] as const,
  eventMembers: (id: string) => ['event', id, 'members'] as const,
  gallery: (eventId: string) => ['gallery', eventId] as const,
  processingStatus: (eventId: string) => ['processing', eventId] as const,
} as const;
