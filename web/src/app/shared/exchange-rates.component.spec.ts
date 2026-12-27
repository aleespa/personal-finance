import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { BookService } from '../core/book.service';
import { ExchangeRates, VersionMeta } from '../core/models';
import { ExchangeRatesComponent } from './exchange-rates.component';

describe('ExchangeRatesComponent', () => {
  function text(exchange_rates: ExchangeRates): string {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    TestBed.inject(BookService).meta.set({ exchange_rates } as VersionMeta);
    const fixture = TestBed.createComponent(ExchangeRatesComponent);
    fixture.detectChanges();
    return (fixture.nativeElement as HTMLElement).textContent?.trim() ?? '';
  }

  it('shows the latest rates', () => {
    expect(text({ rates: ['MX$1 = £0.0420 on 24 Dec 2026'], warnings: [] })).toContain(
      'Latest: MX$1 = £0.0420 on 24 Dec 2026.',
    );
  });

  it('shows warnings', () => {
    expect(text({ rates: [], warnings: ['No MXN exchange rate.'] })).toContain(
      'No MXN exchange rate.',
    );
  });

  it('shows nothing when every account is in pounds', () => {
    expect(text({ rates: [], warnings: [] })).toBe('');
  });
});
