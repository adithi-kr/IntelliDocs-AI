import { useState } from "react";
import api, { errorMessage } from "../api/api";
import { Inline } from "./FormattedText";

const LETTERS = "ABCD";

const whenAgain = (days) => (days === 1 ? "tomorrow" : `in ${days} days`);

/** One question. The server marks the answer and plans when to ask it again. */
export default function QuizCard({ card, number, onAnswered }) {
    const [choice, setChoice] = useState(null);
    const [result, setResult] = useState(null);
    const [error, setError] = useState("");

    const answer = async (index) => {
        setChoice(index);
        setError("");
        try {
            const res = await api.post(`/cards/${card.id}/answer`, { choice: index });
            setResult(res.data);
            onAnswered?.(res.data.correct);
        } catch (err) {
            setChoice(null);
            setError(errorMessage(err, "Couldn't save that answer. Please try again."));
        }
    };

    return (
        <div className="mcq-card">
            <div className="mcq-head">
                <span className="mcq-num">{number}</span>
                <p className="mcq-question"><Inline text={card.question} /></p>
            </div>

            <div className="mcq-options">
                {card.options.map((option, i) => {
                    let state = "";
                    if (result && i === result.answer) state = "correct";
                    else if (result && i === choice) state = "wrong";
                    else if (i === choice) state = "chosen";

                    return (
                        <button
                            key={LETTERS[i]}
                            className={`mcq-option ${state}`}
                            disabled={choice !== null}
                            onClick={() => answer(i)}
                        >
                            <span className="opt-letter">{LETTERS[i]}</span>
                            <span><Inline text={option} /></span>
                            {state === "correct" && <i className="bi bi-check-circle-fill"></i>}
                            {state === "wrong" && <i className="bi bi-x-circle-fill"></i>}
                        </button>
                    );
                })}
            </div>

            <div aria-live="polite">
                {result && (
                    <div className="mcq-answer">
                        <strong>{result.correct ? "Correct!" : `The answer is ${LETTERS[result.answer]}.`}</strong>{" "}
                        You'll see this again {whenAgain(result.again_in_days)}.
                        {result.explanation && <p><Inline text={result.explanation} /></p>}
                    </div>
                )}
                {error && <div className="notice notice-error" role="alert">{error}</div>}
            </div>
        </div>
    );
}
