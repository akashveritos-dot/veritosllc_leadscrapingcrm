import {describe, expect, it} from 'vitest';
import {formatTime, num} from './api';

describe('formatters', () => {
  it('names the time zone and handles missing times', () => {
    expect(formatTime(null)).toBe('Not recorded');
    expect(formatTime('2026-12-17T15:29:00Z')).toMatch(/2026/);
    expect(formatTime('2026-12-17T15:29:00Z')).toMatch(/[A-Z]{2,}|GMT/);
  });
  it('formats counts', () => expect(num(1633)).toBe((1633).toLocaleString()));
});
