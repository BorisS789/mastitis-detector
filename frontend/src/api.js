export const API_URL = "http://localhost:8000";

export async function predictCsv(file) {
    const formData = new FormData();
    formData.append("file", file);

    const res = await fetch(`${API_URL}/predict/csv`, {
        method: "POST",
        body: formData,
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(
            typeof err.detail === "string"
                ? err.detail
                : `Ошибка сервера (${res.status})`
        );
    }
    return res.json();
}

// ВРЕМЕННО: тестовая история показателей за 7 дней.
// Когда бэкенд сделает GET /cows/{id}/history, заменить тело функции на:
//   const res = await fetch(`${API_URL}/cows/${cowId}/history`);
//   return res.json();
// Формат ответа: [{ date, activity, rumination, temperature }, ...]
export async function getCowHistory(cowId) {
    const res = await fetch(
        `${API_URL}/cows/${encodeURIComponent(cowId)}/history`
    );
    if (!res.ok) throw new Error(`Не удалось загрузить историю (${res.status})`);
    const data = await res.json();
    return data.map((d) => ({
        ...d,
        date: new Date(d.date).toLocaleDateString("ru-RU", {
            day: "2-digit",
            month: "2-digit",
        }),
    }));
}

function round(x, digits) {
    return Number(x.toFixed(digits));
}

// Генератор псевдослучайных чисел, чтобы у одной коровы график не менялся при каждом открытии.
function seeded(seed) {
    let s = 0;
    for (const ch of String(seed)) s = (s * 31 + ch.charCodeAt(0)) >>> 0;
    return () => {
        s = (s * 1664525 + 1013904223) >>> 0;
        return s / 4294967296;
    };
}