export const getFines = async () => {
  const response = await fetch('/api/fines');
  if (!response.ok) throw new Error('Failed to fetch fines');
  return response.json();
};

export const deleteFine = async (index) => {
  const response = await fetch(`/api/fines/${index}`, { method: 'DELETE' });
  if (!response.ok) throw new Error('Failed to delete fine');
  return response.json();
};

export const getClips = async () => {
  const response = await fetch('/api/clips');
  if (!response.ok) throw new Error('Failed to fetch clips');
  return response.json();
};

export const deleteClip = async (filename) => {
  const response = await fetch(`/api/clips/${encodeURIComponent(filename)}`, { method: 'DELETE' });
  if (!response.ok) throw new Error('Failed to delete clip');
  return response.json();
};