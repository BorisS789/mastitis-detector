import { useState } from "react";
import "./App.css";
import { analyze, API_URL } from "./api";
import CowDetails from "./CowDetails";
import HerdSummary from "./HerdSummary";

const RISK_LABELS = { high: "Высокий", medium: "Средний", low: "Низкий" };

const SENSORS = [
    { key: "accelerometer", label: "Акселерометр (активность)" },
    { key: "rumination", label: "Датчик руминации (жвачка)" },
    { key: "temperature", label: "Датчик температуры" },
];

export default function App() {
    const [files, setFiles] = useState({
        accelerometer: null,
        rumination: null,
        temperature: null,
    });
    const [results, setResults] = useState([]);
    const [sources, setSources] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [selectedCow, setSelectedCow] = useState(null);
    const [showSummary, setShowSummary] = useState(false);

    const hasFiles = Object.values(files).some(Boolean);

    async function handleSubmit() {
        if (!hasFiles) return;
        setLoading(true);
        setError("");
        try {
            const data = await analyze(files);
            setResults(data.predictions);
            setSources(data.sources);
            setShowSummary(false);
        } catch (e) {
            setResults([]);
            setSources(null);
            setError(
                e instanceof TypeError
                    ? "Не удалось связаться с сервером. Запущен ли бэкенд на " + API_URL + "?"
                    : e.message
            );
        } finally {
            setLoading(false);
        }
    }

    const count = (level) => results.filter((r) => r.risk_level === level).length;

    return (
        <div className="page">
            <h1>Раннее выявление мастита</h1>
            <p className="subtitle">
                Загрузите файлы с датчиков: можно один, два или все три. Система
                подсказывает, каких коров осмотреть в первую очередь, диагноз ставит
                ветеринар.
            </p>

            <div className="upload-row">
                <div className="uploads">
                    {SENSORS.map((s) => (
                        <label key={s.key} className="upload-field">
                            <span>{s.label}</span>
                            <input
                                type="file"
                                accept=".csv"
                                onChange={(e) =>
                                    setFiles((f) => ({ ...f, [s.key]: e.target.files[0] ?? null }))
                                }
                            />
                        </label>
                    ))}
                </div>

                <button onClick={handleSubmit} disabled={!hasFiles || loading}>
                    {loading ? "Анализ..." : "Проанализировать"}
                </button>
            </div>

            <button onClick={handleSubmit} disabled={!hasFiles || loading}>
                {loading ? "Анализ..." : "Проанализировать"}
            </button>

            {error && <div className="error">{error}</div>}

            {sources && (
                <div className="sources">
                    {SENSORS.map((s) => (
                        <span
                            key={s.key}
                            className={sources[s.key] ? "src ok" : "src missing"}
                        >
                            {s.label}: {sources[s.key] ? "загружен" : "не загружен"}
                        </span>
                    ))}
                </div>
            )}

            {results.length > 0 && (
                <>
                    <div className="summary">
                        <div className="card high">Высокий риск: {count("high")}</div>
                        <div className="card medium">Средний риск: {count("medium")}</div>
                        <div className="card low">Низкий риск: {count("low")}</div>
                    </div>

                    <button
                        className="secondary"
                        onClick={() => setShowSummary((v) => !v)}
                    >
                        {showSummary ? "Скрыть сводку" : "Сводка по стаду"}
                    </button>

                    {showSummary && <HerdSummary results={results} />}

                    <table>
                        <thead>
                            <tr>
                                <th>Корова</th>
                                <th>Вероятность</th>
                                <th>Уровень риска</th>
                            </tr>
                        </thead>
                        <tbody>
                            {results.map((r) => (
                                <tr
                                    key={r.cow_id}
                                    className="clickable"
                                    tabIndex={0}
                                    onClick={() => setSelectedCow(r)}
                                    onKeyDown={(e) => {
                                        if (e.key === "Enter") setSelectedCow(r);
                                    }}
                                >
                                    <td>{r.cow_id}</td>
                                    <td>{Math.round(r.probability * 100)}%</td>
                                    <td>
                                        <span className={`badge ${r.risk_level}`}>
                                            {RISK_LABELS[r.risk_level] ?? r.risk_level}
                                        </span>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </>
            )}

            {selectedCow && (
                <CowDetails cow={selectedCow} onClose={() => setSelectedCow(null)} />
            )}
        </div>
    );
}