'use strict';

document.documentElement.classList.add('js');
const menuButton = document.querySelector('.menu-toggle');
const navigation = document.querySelector('#navigation');
menuButton.hidden = false;
function closeMenu() {
  navigation.classList.remove('is-open');
  menuButton.setAttribute('aria-expanded', 'false');
}
menuButton.addEventListener('click', () => {
  const open = menuButton.getAttribute('aria-expanded') !== 'true';
  menuButton.setAttribute('aria-expanded', String(open));
  navigation.classList.toggle('is-open', open);
});
navigation.addEventListener('click', event => { if (event.target.closest('a')) closeMenu(); });
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menuButton.getAttribute('aria-expanded') === 'true') {
    closeMenu();
    menuButton.focus();
  }
});
document.addEventListener('click', event => {
  if (!navigation.contains(event.target) && !menuButton.contains(event.target)) closeMenu();
});

const examples = {
  files: {
    command: 'Find report.pdf in Downloads.',
    steps: [
      ['Use the location you named', 'Resolve your actual Windows Downloads folder.'],
      ['Search by filename', 'Return matching paths within the search limits.'],
      ['Keep the choice clear', 'Ask you to choose if there are multiple matches.']
    ]
  },
  apps: {
    command: 'Open Calculator.',
    steps: [
      ['Understand the request', 'Choose the Windows application tool.'],
      ['Open or focus the app', 'Focus a matching open window, or try to launch Calculator.'],
      ['Check the tool result', 'Report success or explain why the app could not be opened.']
    ]
  },
  text: {
    command: 'Create notes.txt in Documents with the text Hello, VoxMate.',
    steps: [
      ['Resolve your Documents folder', 'Use the folder registered to your Windows account.'],
      ['Create a new text file', 'Write the supplied text to notes.txt.'],
      ['Protect an existing file', 'Refuse to overwrite if notes.txt already exists.']
    ]
  }
};
const exampleCommand = document.querySelector('#example-command');
const exampleSteps = document.querySelector('#example-steps');
document.querySelectorAll('[data-example]').forEach(button => {
  button.addEventListener('click', () => {
    const example = examples[button.dataset.example];
    if (!example) return;
    document.querySelectorAll('[data-example]').forEach(tab => {
      const active = tab === button;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-pressed', String(active));
    });
    exampleCommand.textContent = example.command;
    exampleSteps.replaceChildren(...example.steps.map(([title, description]) => {
      const item = document.createElement('li');
      const check = document.createElement('span');
      check.className = 'step-check';
      check.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#check-icon"/></svg>';
      const content = document.createElement('div');
      const heading = document.createElement('strong');
      heading.textContent = title;
      const paragraph = document.createElement('p');
      paragraph.textContent = description;
      content.append(heading, paragraph);
      item.append(check, content);
      return item;
    }));
  });
});

let toastTimeout;
function showToast(message) {
  const toast = document.querySelector('#toast');
  toast.textContent = message;
  toast.classList.add('visible');
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove('visible'), 4500);
}
async function copyText(text, element) {
  try {
    if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
    await navigator.clipboard.writeText(text);
    showToast('Copied to clipboard.');
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(element);
    selection.removeAllRanges();
    selection.addRange(range);
    showToast('Text selected. Use your device’s Copy command.');
  }
}
document.querySelector('#copy-command').addEventListener('click', () => copyText(exampleCommand.textContent, exampleCommand));
const checksum = document.querySelector('#release-sha');
document.querySelector('#copy-checksum').addEventListener('click', () => copyText(checksum.textContent, checksum));

if (/Macintosh|Mac OS|Android|iPhone|iPad|Linux/i.test(navigator.userAgent) && !/Windows/i.test(navigator.userAgent)) {
  document.querySelector('#platform-note').hidden = false;
}

// release.json is generated from the real ZIP by build.py. No tracking, API or cookies.
fetch('release.json', { cache: 'no-cache' }).then(response => {
  if (!response.ok) throw new Error('Release metadata unavailable');
  return response.json();
}).then(release => {
  const url = new URL(release.downloadUrl, window.location.href);
  if (!['https:', 'http:'].includes(url.protocol)) throw new Error('Invalid download URL');
  document.querySelectorAll('[data-download]').forEach(link => {
    link.href = url.href;
    // Cross-origin downloads are controlled by the release host's headers.
    if (url.origin !== window.location.origin) link.removeAttribute('download');
    else link.setAttribute('download', release.filename);
  });
  document.querySelectorAll('[data-release-size]').forEach(node => {
    node.textContent = `${(release.bytes / 1024 / 1024).toFixed(1)} MiB ZIP`;
  });
  document.querySelectorAll('[data-release-label]').forEach(node => { node.textContent = release.label; });
  const date = document.querySelector('[data-release-date]');
  date.dateTime = release.date;
  date.textContent = new Intl.DateTimeFormat('en', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${release.date}T12:00:00Z`));
  if (/^[a-f0-9]{64}$/i.test(release.sha256)) checksum.textContent = release.sha256;
}).catch(() => {
  // The page and direct download links remain usable without JavaScript/metadata.
});
