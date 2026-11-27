// Static links are generated from verified metadata. Refresh from GitHub when the browser can reach it.
async function refreshDownload(group) {
  const { releaseRepo, appName } = group.dataset;
  const repository = `https://github.com/Fel101/${releaseRepo}`;
  try {
    const response = await fetch(`https://api.github.com/repos/Fel101/${releaseRepo}/releases/latest`, {
      headers: { Accept: 'application/vnd.github+json' },
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error('Release unavailable');
    const { tag_name: tag, assets } = await response.json();
    if (!/^v?\d+\.\d+\.\d+$/.test(tag)) throw new Error('Unexpected release tag');
    const executables = assets.filter(asset => asset.name.toLowerCase().endsWith('.exe'));
    const installer = executables[0];
    const checksum = assets.find(asset => asset.name === 'SHA256SUMS');
    const releasePath = `${repository}/releases/download/${tag}/`;
    const valid = asset => asset?.browser_download_url === releasePath + encodeURIComponent(asset?.name);
    if (executables.length !== 1 || !valid(installer) || !valid(checksum)
        || !Number.isSafeInteger(installer.size) || installer.size <= 0) throw new Error('Unexpected release assets');
    const version = tag.replace(/^v/, '');
    const size = `${(installer.size / 1_000_000).toFixed(1)} MB`;
    const link = group.querySelector('[data-installer]');
    link.href = installer.browser_download_url;
    link.setAttribute('aria-label', `Download ${appName} for Windows, version ${version}, ${size}`);
    group.querySelector('[data-release-size]').textContent = `v${version} · ${size}`;
    group.querySelector('[data-release-notes]').href = `${repository}/releases/tag/${tag}`;
    group.querySelector('[data-checksum]').href = checksum.browser_download_url;
  } catch {
    const latest = document.createElement('a');
    latest.href = `${repository}/releases/latest`;
    latest.textContent = 'Check for a newer release';
    latest.setAttribute('aria-label', `Check GitHub for a newer ${appName} release`);
    group.append(latest);
  }
}

document.querySelectorAll('[data-release-repo]').forEach(refreshDownload);
