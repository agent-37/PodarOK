// Берем адрес из .env (VITE_CATALOG_API=http://localhost:8002)
const API_URL = import.meta.env.VITE_CATALOG_API || 'http://localhost:8002';

const btnHealth = document.getElementById('btnHealth');
const btnCategories = document.getElementById('btnCategories');
const output = document.getElementById('output');
const badge = document.getElementById('badge');

async function sendRequest(endpoint) {
  const url = `${API_URL}${endpoint}`;
  output.textContent = `Запрос к ${url}...`;
  badge.className = 'status';
  badge.style.display = 'none';

  try {
    const res = await fetch(url);
    const data = await res.json().catch(() => ({}));

    badge.style.display = 'inline-block';
    badge.textContent = `Status: ${res.status}`;
    badge.className = `status ${res.ok ? 'ok' : 'err'}`;

    output.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    badge.style.display = 'inline-block';
    badge.textContent = 'Ошибка соединения';
    badge.className = 'status err';
    output.textContent = `Не удалось связаться с сервером:\n${err.message}\n\nУбедитесь, что контейнеры запущены (docker compose up -d)`;
  }
}

btnHealth.addEventListener('click', () => sendRequest('/health'));
btnCategories.addEventListener('click', () => sendRequest('/categories'));