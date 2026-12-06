import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { BanksPage } from './banks.page';

describe('BanksPage', () => {
  it('shows the banks table', () => {
    TestBed.configureTestingModule({
      imports: [BanksPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    const fixture = TestBed.createComponent(BanksPage);
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).querySelector('app-banks-card')).not.toBeNull();
  });
});
