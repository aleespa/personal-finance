import { DayFirstDateAdapter } from './day-first-date-adapter';
import { TestBed } from '@angular/core/testing';

describe('DayFirstDateAdapter', () => {
  const adapter = () => {
    TestBed.configureTestingModule({ providers: [DayFirstDateAdapter] });
    return TestBed.inject(DayFirstDateAdapter);
  };

  it('reads dd/mm/yyyy day first', () => {
    const d = adapter().parse('05/01/2026') as Date;
    expect([d.getFullYear(), d.getMonth(), d.getDate()]).toEqual([2026, 0, 5]);
  });

  it('reads ISO dates and other separators', () => {
    const a = adapter();
    expect((a.parse('2026-03-09') as Date).getMonth()).toBe(2);
    expect((a.parse('9.3.2026') as Date).getDate()).toBe(9);
  });

  it('rejects impossible and unreadable text', () => {
    const a = adapter();
    expect(a.isValid(a.parse('31/02/2026') as Date)).toBe(false);
    expect(a.isValid(a.parse('hello') as Date)).toBe(false);
    expect(a.parse('')).toBeNull();
  });
});
