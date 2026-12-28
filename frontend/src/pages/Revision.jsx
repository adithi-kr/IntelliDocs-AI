import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import DashboardLayout from "../layouts/DashboardLayout";
import QuizCard from "../components/QuizCard";
import api, { errorMessage } from "../api/api";
import "../styles/DocumentDetails.css";

const title = (filename) => filename.replace(/\.pdf$/i, "");

function Revision() {
    const [data, setData] = useState(null);
    const [error, setError] = useState("");
    const [answered, setAnswered] = useState(0);
    const [round, setRound] = useState(0);

    useEffect(() => {
        api.get("/revision")
            .then((res) => setData(res.data))
            .catch((err) => setError(errorMessage(err, "Couldn't load your questions.")));
    }, [round]);

    const nextRound = () => {
        setAnswered(0);
        setData(null);
        setRound((r) => r + 1);
        window.scrollTo(0, 0);
    };

    return (
        <DashboardLayout>
            <div className="page-head">
                <div>
                    <h1>Revision</h1>
                    <p>Questions you've answered before, back when it's time to check you still know them.</p>
                </div>
            </div>

            {error && (
                <div className="notice notice-error mb-4" role="alert">
                    <i className="bi bi-exclamation-circle"></i> {error}
                </div>
            )}

            {!data && !error && <p>Loading your questions…</p>}

            {data && data.cards.length === 0 && (
                <div className="empty-state">
                    <i className="bi bi-check2-circle"></i>
                    <h3>{data.accuracy.length ? "All done for today" : "Nothing to revise yet"}</h3>
                    <p>
                        {data.accuracy.length
                            ? "Questions you got wrong come back tomorrow. The ones you know wait longer."
                            : "Answer some quiz questions in a study pack and they'll come back here."}
                    </p>
                    <Link to="/documents" className="btn-ink">Open my library</Link>
                </div>
            )}

            {data?.cards.length > 0 && (
                <>
                    <div className="panel-toolbar">
                        <span>{answered} of {data.cards.length} answered · {data.due} due today</span>
                    </div>
                    <div className="mcq-list">
                        {data.cards.map((card, i) => (
                            <div key={card.id}>
                                <Link to={`/documents/${card.document_id}`} className="quiz-source">{title(card.filename)}</Link>
                                <QuizCard card={card} number={i + 1} onAnswered={() => setAnswered((n) => n + 1)} />
                            </div>
                        ))}
                    </div>
                    {answered === data.cards.length && (
                        <button className="btn-ink mt-4" onClick={nextRound}>
                            {data.due > data.cards.length ? "Next questions" : "Finish"}
                        </button>
                    )}
                </>
            )}

            {data?.accuracy.length > 0 && (
                <section className="section-block mt-4">
                    <h2>How well you know each document</h2>
                    <ul className="accuracy">
                        {data.accuracy.map((a) => (
                            <li key={a.document_id}>
                                <Link to={`/documents/${a.document_id}`}>{title(a.filename)}</Link>
                                <span className="accuracy-bar" aria-hidden="true"><span style={{ width: `${a.percent}%` }} /></span>
                                <span>{a.percent}% of {a.answers} answer{a.answers === 1 ? "" : "s"}</span>
                            </li>
                        ))}
                    </ul>
                </section>
            )}
        </DashboardLayout>
    );
}

export default Revision;
