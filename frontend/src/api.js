export const API_URL = "http://localhost:8000";

// files: { accelerometer, rumination, temperature }, each is a File or null
export async function analyze(files) {
    const formData = new FormData();
    for (const [name, file] of Object.entries(files)) {
        if (file) formData.append(name, file);
    }

    const res = await fetch(`${API_URL}/analyze`, {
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