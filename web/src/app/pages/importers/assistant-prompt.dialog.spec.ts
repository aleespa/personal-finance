import { Clipboard } from '@angular/cdk/clipboard';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MAT_DIALOG_DATA } from '@angular/material/dialog';

import { AssistantPromptData, AssistantPromptDialog } from './assistant-prompt.dialog';

describe('AssistantPromptDialog', () => {
  let http: HttpTestingController;

  async function setup(data: Partial<AssistantPromptData> = {}) {
    TestBed.configureTestingModule({
      imports: [AssistantPromptDialog],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: MAT_DIALOG_DATA,
          useValue: { bookId: 'a', content: 'cash', routed: false, ...data },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(AssistantPromptDialog);
    fixture.detectChanges();
    return fixture;
  }

  const url = (content: string, routed = false) =>
    `/api/books/a/importers/prompt?content=${content}&routed=${routed}`;
  const el = (f: ComponentFixture<unknown>) => f.nativeElement as HTMLElement;
  const copyButton = (f: ComponentFixture<unknown>) =>
    el(f).querySelector<HTMLButtonElement>('button.copy')!;

  async function answer(f: ComponentFixture<unknown>, at: string, prompt: string) {
    http.expectOne((r) => r.urlWithParams === at).flush({ prompt });
    await f.whenStable();
    f.detectChanges();
  }

  it('shows the prompt and copies it', async () => {
    const fixture = await setup();
    expect(copyButton(fixture).disabled).toBe(true);
    await answer(fixture, url('cash'), 'Write a script');
    expect(el(fixture).querySelector('textarea')!.value).toBe('Write a script');
    const copy = vi.spyOn(TestBed.inject(Clipboard), 'copy').mockReturnValue(true);
    copyButton(fixture).click();
    fixture.detectChanges();
    expect(copy).toHaveBeenCalledWith('Write a script');
    expect(el(fixture).querySelector('[role=status]')!.textContent).toContain('Copied');
  });

  it('says how to copy by hand when copying fails', async () => {
    const fixture = await setup();
    await answer(fixture, url('cash'), 'Write a script');
    vi.spyOn(TestBed.inject(Clipboard), 'copy').mockReturnValue(false);
    copyButton(fixture).click();
    fixture.detectChanges();
    expect(el(fixture).querySelector('[role=status]')!.textContent).toContain("Couldn't copy");
  });

  it('loads the prompt for other contents, and offers Both only with a routing table', async () => {
    const fixture = await setup({ routed: true });
    await answer(fixture, url('cash', true), 'Cash');
    const toggles = Array.from(
      el(fixture).querySelectorAll<HTMLElement>('mat-button-toggle button'),
    );
    expect(toggles.map((t) => t.textContent?.trim())).toEqual([
      'Bank account or card',
      'Investments',
      'Both',
    ]);
    toggles[2].click();
    fixture.detectChanges();
    await answer(fixture, url('both', true), 'Both kinds');
    expect(el(fixture).querySelector('textarea')!.value).toBe('Both kinds');
  });

  it('has no Both without a routing table', async () => {
    const fixture = await setup();
    await answer(fixture, url('cash'), 'Cash');
    expect(el(fixture).querySelectorAll('mat-button-toggle').length).toBe(2);
  });
});
