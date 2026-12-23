"use client";

export default function Error({ reset }: { reset: () => void }) {
  return (
    <>
      <h1>The data did not load</h1>
      <p className="lead">Check that the API is running: <code>uvicorn backcheck.api:app</code></p>
      <p><button onClick={reset}>Try again</button></p>
    </>
  );
}
