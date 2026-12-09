import { useEffect, useState } from "react";
import {
    LineChart,
    Line,
    XAxis,
    YAxis,
    Tooltip,
    CartesianGrid,
    ReferenceLine,
    ResponsiveContainer,
} from "recharts";
import { getCowHistory } from "./api";

const METRICS = [
    { key: "temperature", title: "Температура, °C", color: "#dc2626" },
    { key: "rumination", title: "Жвачка, мин/сутки", color: "#2563eb" },
    { key: "activity", title: "Активность, шагов/час", color: "#16a34a" },
];

const RISK_LABELS = { high: "Высокий", medium: "Средний", low: "Низкий" };
const NORM_COLOR = "#7c3aed";

const average = (values) => values.reduce((a, b) => a + b, 0) / values.length;

export default function CowDetails({ cow, onClose }) {
    const [history, setHistory] = useState([]);
    const [error, setError] = useState("");

    // Загрузка истории показателей
    useEffect(() => {
        let cancelled = false;
        getCowHistory(cow.cow_id)
            .then((h) => {
                if (!cancelled) setHistory(h);
            })
            .catch((e) => {
                if (!cancelled) setError(e.message);
            });
        return () => {
            cancelled = true;
        };
    }, [cow]);

    // Закрытие по клавише Esc
    useEffect(() => {
        const onKey = (e) => {
            if (e.key === "Escape") onClose();
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [onClose]);

    // Данные есть, только если файл соответствующего датчика был загружен
    const hasData = (key) => history.some((d) => d[key] != null);

    // Индивидуальная норма: среднее за первые 3 дня недели
    const norm = (key) => average(history.slice(0, 3).map((d) => d[key]));

    const deviation = (key) => {
        const last = history[history.length - 1][key];
        return ((last - norm(key)) / norm(key)) * 100;
    };

    return (
        <div className="overlay" onClick={onClose}>
            <div className="modal" onClick={(e) => e.stopPropagation()}>
                <div className="modal-header">
                    <h2>
                        Корова {cow.cow_id}{" "}
                        <span className={`badge ${cow.risk_level}`}>
                            {RISK_LABELS[cow.risk_level]}
                        </span>
                    </h2>
                    <button className="secondary" onClick={onClose}>
                        Закрыть
                    </button>
                </div>

                {error && <div className="error">{error}</div>}

                <p>
                    Вероятность мастита: <b>{Math.round(cow.probability * 100)}%</b>
                </p>

                {history.length > 0 && (
                    <>
                        <h3>Отклонение от индивидуальной нормы</h3>
                        <ul className="deviations">
                            {METRICS.map((m) => {
                                if (!hasData(m.key)) {
                                    return (
                                        <li key={m.key}>
                                            {m.title}: <i>данные не загружены</i>
                                        </li>
                                    );
                                }
                                const dev = deviation(m.key);
                                return (
                                    <li key={m.key}>
                                        {m.title}:{" "}
                                        <b>
                                            {dev > 0 ? "+" : ""}
                                            {dev.toFixed(1)}%
                                        </b>
                                    </li>
                                );
                            })}
                        </ul>

                        {METRICS.map((m) => (
                            <div key={m.key} className="chart-block">
                                <h3>{m.title}</h3>
                                {hasData(m.key) ? (
                                    <>
                                        <p className="norm-caption" style={{ color: NORM_COLOR }}>
                                            Пунктир: индивидуальная норма (
                                            {norm(m.key).toFixed(m.key === "temperature" ? 1 : 0)})
                                        </p>
                                        <ResponsiveContainer width="100%" height={180}>
                                            <LineChart data={history}>
                                                <CartesianGrid strokeDasharray="3 3" />
                                                <XAxis dataKey="date" />
                                                <YAxis domain={["auto", "auto"]} />
                                                <Tooltip />
                                                <ReferenceLine
                                                    y={norm(m.key)}
                                                    stroke={NORM_COLOR}
                                                    strokeWidth={2}
                                                    strokeDasharray="6 4"
                                                />
                                                <Line
                                                    type="monotone"
                                                    dataKey={m.key}
                                                    stroke={m.color}
                                                    strokeWidth={2}
                                                />
                                            </LineChart>
                                        </ResponsiveContainer>
                                    </>
                                ) : (
                                    <p className="not-uploaded">
                                        Данные не загружены: файл этого датчика не был выбран.
                                    </p>
                                )}
                            </div>
                        ))}
                    </>
                )}
            </div>
        </div>
    );
}