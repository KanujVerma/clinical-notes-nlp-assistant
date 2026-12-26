import { act, render, screen, fireEvent } from '@testing-library/react';
import ExplainerTrigger from './ExplainerTrigger';
import { api } from '../api/client';

vi.mock('../lib/aiStatus', () => ({ useAiAvailable: () => true }));

describe('ExplainerTrigger — medication', () => {
  it('renders info button when medication is NOT in dictionary (hasDictionaryEntry=false)', () => {
    render(<ExplainerTrigger value="unknowndrug" kind="medication" />);
    expect(screen.getByRole('button', { name: /show explanation/i })).toBeInTheDocument();
  });

  it('renders info button when medication is in dictionary', () => {
    render(<ExplainerTrigger value="metformin" kind="medication" />);
    expect(screen.getByRole('button', { name: /show explanation/i })).toBeInTheDocument();
  });

  it('shows popover with medication name on click', () => {
    render(<ExplainerTrigger value="metformin" kind="medication" />);
    fireEvent.click(screen.getByRole('button', { name: /show explanation/i }));
    expect(screen.getByText('Metformin')).toBeInTheDocument();
  });

  it('hides popover on second click (toggle)', () => {
    render(<ExplainerTrigger value="metformin" kind="medication" />);
    const btn = screen.getByRole('button', { name: /show explanation/i });
    fireEvent.click(btn);
    expect(screen.getByText('Metformin')).toBeInTheDocument();
    fireEvent.click(btn);
    expect(screen.queryByText('Metformin')).not.toBeInTheDocument();
  });

  it('calls e.stopPropagation on click', () => {
    const parentHandler = vi.fn();
    render(
      <div onClick={parentHandler}>
        <ExplainerTrigger value="metformin" kind="medication" />
      </div>
    );
    fireEvent.click(screen.getByRole('button', { name: /show explanation/i }));
    expect(parentHandler).not.toHaveBeenCalled();
  });
});

describe('ExplainerTrigger — abbreviation', () => {
  it('renders info button when abbreviation is unknown but not denylisted (hasDictionaryEntry=false)', () => {
    render(<ExplainerTrigger value="with meals" kind="abbreviation" />);
    expect(screen.getByRole('button', { name: /show explanation/i })).toBeInTheDocument();
  });

  it('renders null when abbreviation is unknown and denylisted', () => {
    const { container } = render(<ExplainerTrigger value="twice daily" kind="abbreviation" />);
    expect(container.firstChild).toBeNull();
  });

  it('renders info button for a known abbreviation (BID)', () => {
    render(<ExplainerTrigger value="BID" kind="abbreviation" />);
    expect(screen.getByRole('button', { name: /show explanation/i })).toBeInTheDocument();
  });

  it('shows popover with abbreviation expansion on click', () => {
    render(<ExplainerTrigger value="BID" kind="abbreviation" />);
    fireEvent.click(screen.getByRole('button', { name: /show explanation/i }));
    expect(screen.getByText('Twice daily')).toBeInTheDocument();
  });
});

describe('ExplainerTrigger — AI modal flow', () => {
  it('shows AI modal when AI action is clicked on a hit', async () => {
    // Mock api.aiExplain to return a pending promise (so we can check loading state)
    vi.spyOn(api, 'aiExplain').mockReturnValue(new Promise(() => {}));

    render(
      <ExplainerTrigger
        value="metformin"
        kind="medication"
      />
    );

    fireEvent.click(screen.getByLabelText('Show explanation'));
    // 'metformin' is a known medication → popover appears with "Explain in more detail"
    fireEvent.click(await screen.findByText(/Explain in more detail/i));

    // Modal should be visible (loading state)
    expect(await screen.findByText(/Generating explanation/i)).toBeInTheDocument();
  });

  it('passes actual value on dictionary miss and closes cleanly on trigger mousedown+click', async () => {
    const spy = vi.spyOn(api, 'aiExplain').mockReturnValue(new Promise(() => {}));
    render(<ExplainerTrigger value="unknowndrug" kind="medication" />);
    const btn = screen.getByRole('button', { name: /show explanation/i });

    fireEvent.click(btn);
    expect(screen.getByText('unknowndrug')).toBeInTheDocument();
    expect(screen.queryByText('Clinical Terms')).not.toBeInTheDocument();

    // Real browsers dispatch mousedown before click on toggle close.
    fireEvent.mouseDown(btn);
    fireEvent.click(btn);
    expect(screen.queryByTestId('popover')).not.toBeInTheDocument();

    // Reopen and request AI explanation for the actual term.
    fireEvent.click(btn);
    fireEvent.click(await screen.findByText('Generate AI explanation'));
    expect(spy).toHaveBeenCalledWith({ kind: 'medication', value: 'unknowndrug', context: undefined });
  });

  it('ignores stale AI explanation responses after closing and reopening', async () => {
    type ExplainResp = Awaited<ReturnType<typeof api.aiExplain>>;
    let resolveFirst!: (v: ExplainResp) => void;
    let resolveSecond!: (v: ExplainResp) => void;
    const spy = vi.spyOn(api, 'aiExplain')
      .mockImplementationOnce(() => new Promise((r) => { resolveFirst = r; }))
      .mockImplementationOnce(() => new Promise((r) => { resolveSecond = r; }));

    render(<ExplainerTrigger value="unknowndrug" kind="medication" />);
    const btn = screen.getByRole('button', { name: /show explanation/i });

    fireEvent.click(btn);
    fireEvent.click(await screen.findByText('Generate AI explanation'));
    fireEvent.click(screen.getByRole('button', { name: /close/i }));

    fireEvent.click(btn);
    fireEvent.click(await screen.findByText('Generate AI explanation'));

    await act(async () => {
      resolveFirst({ explanation: { whatItIs: 'STALE', commonUse: 'STALE', plainLanguage: 'STALE' }, modelUsed: 'm' });
    });
    expect(screen.queryByText('STALE')).not.toBeInTheDocument();

    resolveSecond({ explanation: { whatItIs: 'FRESH_WHAT', commonUse: 'FRESH_USE', plainLanguage: 'FRESH_PLAIN' }, modelUsed: 'm' });
    expect(await screen.findByText('FRESH_WHAT')).toBeInTheDocument();
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
