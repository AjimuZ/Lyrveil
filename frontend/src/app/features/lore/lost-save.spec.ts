// A save whose answer is lost: when it is looked for, and when the next one is sent (T-LOR-16).
import { ApiError } from '../../core/api/api-error';
import { LostSave } from './lost-save';

describe('LostSave', () => {
  const lost = new ApiError('NETWORK', 0);
  let saves: LostSave<string>;
  /** The two requests: what is stored, and what the search answers. */
  const save = vi.fn<() => Promise<number>>();
  const find = vi.fn<() => Promise<string | null>>();

  beforeEach(() => {
    saves = new LostSave();
    save.mockReset();
    find.mockReset();
  });

  it('answers what was saved, and looks for nothing after an answer or a refusal', async () => {
    save.mockResolvedValueOnce(1);
    expect(await saves.send(save, find)).toEqual({ saved: 1 });
    const refusal = new ApiError('VALIDATION_ERROR', 422, 'Voce 1: Il titolo è troppo lungo.');
    save.mockRejectedValueOnce(refusal);
    await expect(saves.send(save, find)).rejects.toBe(refusal);
    expect(find).not.toHaveBeenCalled();
  });

  it('answers what it finds after a save without an answer, and sends the next one', async () => {
    save.mockRejectedValueOnce(lost);
    find.mockResolvedValueOnce('Aldara');
    expect(await saves.send(save, find)).toEqual({ found: 'Aldara' });
    save.mockResolvedValueOnce(2);
    expect(await saves.send(save, find)).toEqual({ saved: 2 });
    expect(find).toHaveBeenCalledTimes(1);
  });

  it('looks again before the next save, which waits until somebody can tell', async () => {
    save.mockRejectedValueOnce(lost);
    find.mockRejectedValueOnce(lost);
    await expect(saves.send(save, find)).rejects.toBe(lost);
    expect(save).toHaveBeenCalledTimes(1);

    // Nobody answers yet: nothing is sent.
    const later = vi.fn<() => Promise<string | null>>();
    find.mockRejectedValueOnce(lost);
    await expect(saves.send(save, later)).rejects.toBe(lost);
    expect(save).toHaveBeenCalledTimes(1);

    // The save before is there. It is found with its own search, not with that of the save that waits.
    find.mockResolvedValueOnce('Aldara');
    expect(await saves.send(save, later)).toEqual({ found: 'Aldara' });
    expect(save).toHaveBeenCalledTimes(1);
    expect(later).not.toHaveBeenCalled();
  });

  it('sends the next save when the one before is not there or no longer matters', async () => {
    save.mockRejectedValueOnce(lost);
    find.mockResolvedValue(null);
    await expect(saves.send(save, find)).rejects.toBe(lost);
    save.mockResolvedValueOnce(3);
    expect(await saves.send(save, find)).toEqual({ saved: 3 });
    expect(find).toHaveBeenCalledTimes(2);

    save.mockRejectedValueOnce(lost);
    await expect(saves.send(save, find)).rejects.toBe(lost);
    saves.forget();
    save.mockResolvedValueOnce(4);
    expect(await saves.send(save, find)).toEqual({ saved: 4 });
    expect(find).toHaveBeenCalledTimes(3);
  });
});
