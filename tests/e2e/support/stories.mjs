// Plays the text model that proposes worlds, entries and scenarios (T-LOR-16, T-LOR-17). The job itself is tested in the
// backend, with a stand-in for the model.

/**
 * Every request to `path`, one of the routes that start a `story_draft`, gets the next one of `proposals`, at the third
 * read of its job. Returns the bodies that the page sent, in order.
 */
export async function playStories(page, path, proposals) {
  const asked = [];
  const reads = new Map();
  const queued = (id) => ({ id, kind: 'story_draft', status: 'queued', queue_position: 1 });
  await page.route(`**/api/v1${path}`, async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued(`storia-${asked.length}`) });
  });
  await page.route('**/api/v1/jobs/storia-*', async (route) => {
    const id = route.request().url().split('/').pop();
    reads.set(id, (reads.get(id) ?? 0) + 1);
    const done = reads.get(id) > 2;
    await route.fulfill({
      json: {
        ...queued(id),
        status: done ? 'completed' : 'running',
        queue_position: 0,
        stage: 'run',
        attempt: 1,
        max_attempts: 2,
        error_code: null,
        error_detail: null,
        result: done ? proposals[Number(id.split('-')[1]) - 1] : null,
      },
    });
  });
  return asked;
}
