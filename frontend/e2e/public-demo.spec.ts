import { expect, test } from '@playwright/test';

test('preserves edits and decisions when the current demo conversation is selected again', async ({
  page,
}) => {
  await page.goto('/demo');
  const current = page.getByRole('button', { name: /A delayed keyboard delivery/ });
  const editor = page.getByRole('textbox', { name: 'Edit the fictional draft' });
  const approve = page.getByRole('button', { name: 'Simulate approval' });
  const original = await editor.inputValue();
  await editor.fill('Edited fictional reply.');
  await expect(approve).toBeDisabled();
  await current.press('Enter');
  await expect(editor).toHaveValue('Edited fictional reply.');
  await expect(approve).toBeDisabled();

  await page.getByRole('button', { name: 'Save demo edit' }).click();
  await approve.click();
  await current.press('Space');
  await expect(editor).toBeDisabled();
  await expect(page.getByRole('status')).toHaveText('Demo approval recorded in this page only.');

  await page.reload();
  await expect(editor).toHaveValue(original);
  await expect(approve).toBeEnabled();
});
