import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { useLocation, useNavigate } from "react-router-dom";
import Sidebar from "../components/Sidebar";
import Header from "../components/Header";
import RightPanel from "../components/RightPanel";

import {
  Scale,
  Paperclip,
  Send,
  Plus,
  MessageSquare,
  FileText,
  Loader2,
  Copy,
  Check,
  ThumbsUp,
  ThumbsDown,
  Share2,
  RotateCcw,
  MoreHorizontal,
} from "lucide-react";


/* ============================================================
   TYPES
============================================================ */

interface SourceDocument {
  content: string;
  act?: string | null;
  section?: string | null;
  title?: string | null;
  page?: number | null;
  url?: string | null;
}


interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: SourceDocument[];
  streaming?: boolean;
}


/* ============================================================
   API CONFIG
============================================================ */

const API_BASE_URL =
  import.meta.env.VITE_API_URL ||
  "http://localhost:8000";


/* ============================================================
   CHAT PAGE
============================================================ */

export default function Chat() {

  const location = useLocation();
  const navigate = useNavigate();
  const submittedRouteQuestion = useRef<string | null>(null);

  /* ----------------------------------------------------------
     STATE
  ---------------------------------------------------------- */

  const [message, setMessage] = useState("");

  const [messages, setMessages] =
    useState<ChatMessage[]>([]);

  const [loading, setLoading] =
    useState(false);

  const [error, setError] =
    useState("");

  const [copiedIndex, setCopiedIndex] =
    useState<number | null>(null);

  const [feedback, setFeedback] =
    useState<Record<number, "up" | "down">>({});

  const [openMenuIndex, setOpenMenuIndex] =
    useState<number | null>(null);


  /* ==========================================================
     RESPONSE ACTIONS
  ========================================================== */

  const handleCopy = async (
    content: string,
    index: number
  ) => {
    if (!content) return;

    try {
      await navigator.clipboard.writeText(content);
      setCopiedIndex(index);

      window.setTimeout(() => {
        setCopiedIndex((current) =>
          current === index ? null : current
        );
      }, 1500);
    } catch (copyError) {
      console.error("Copy failed:", copyError);
    }
  };

  const handleFeedback = (
    index: number,
    value: "up" | "down"
  ) => {
    setFeedback((previous) => ({
      ...previous,
      [index]:
        previous[index] === value
          ? undefined
          : value,
    } as Record<number, "up" | "down">));
  };

  const handleShare = async (content: string) => {
    if (!content) return;

    try {
      if (navigator.share) {
        await navigator.share({
          title: "Indian Legal AI",
          text: content,
        });
      } else {
        await navigator.clipboard.writeText(content);
      }
    } catch (shareError) {
      // User cancelling the native share dialog is not an error.
      console.log("Share cancelled or unavailable:", shareError);
    }
  };

  const handleRegenerate = async (assistantIndex: number) => {
    if (loading) return;

    const userMessage = messages[assistantIndex - 1];

    if (
      !userMessage ||
      userMessage.role !== "user" ||
      !userMessage.content.trim()
    ) {
      return;
    }

    const query = userMessage.content.trim();

    setError("");
    setLoading(true);

    setMessages((previous) => {
      const updated = [...previous];

      if (updated[assistantIndex]?.role === "assistant") {
        updated[assistantIndex] = {
          ...updated[assistantIndex],
          content: "",
          sources: [],
          streaming: true,
        };
      }

      return updated;
    });

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v1/rag/query/stream`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          body: JSON.stringify({
            query,
            k: 4,
            act: null,
          }),
        }
      );

      if (!response.ok) {
        let errorMessage =
          `Backend returned HTTP ${response.status}`;

        try {
          const errorData = await response.json();

          if (errorData?.detail) {
            errorMessage =
              typeof errorData.detail === "string"
                ? errorData.detail
                : JSON.stringify(errorData.detail);
          }
        } catch {
          // Ignore JSON parse errors.
        }

        throw new Error(errorMessage);
      }

      if (!response.body) {
        throw new Error(
          "Backend did not return a streaming response."
        );
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, {
          stream: true,
        });

        const events = buffer.split(/\r?\n\r?\n/);
        buffer = events.pop() || "";

        for (const event of events) {
          if (!event.trim()) continue;

          const lines = event.split(/\r?\n/);
          let eventType = "message";
          let eventData = "";

          for (const line of lines) {
            if (line.startsWith("event:")) {
              eventType = line.substring(6).trim();
            }

            if (line.startsWith("data:")) {
              const rawData = line.startsWith("data: ")
                ? line.substring(6)
                : line.substring(5);

              eventData += rawData;
            }
          }

          if (eventType === "sources") {
            try {
              const sources: SourceDocument[] =
                JSON.parse(eventData);

              setMessages((previous) => {
                const updated = [...previous];

                if (
                  updated[assistantIndex]?.role ===
                  "assistant"
                ) {
                  updated[assistantIndex] = {
                    ...updated[assistantIndex],
                    sources,
                  };
                }

                return updated;
              });
            } catch (sourceError) {
              console.error(
                "Source parsing failed:",
                sourceError
              );
            }
          }

          if (eventType === "token") {
            let token = "";

            try {
              token = JSON.parse(eventData);
            } catch {
              token = eventData;
            }

            if (!token) continue;

            setMessages((previous) => {
              const updated = [...previous];

              if (
                updated[assistantIndex]?.role ===
                "assistant"
              ) {
                updated[assistantIndex] = {
                  ...updated[assistantIndex],
                  content:
                    updated[assistantIndex].content +
                    token,
                  streaming: true,
                };
              }

              return updated;
            });
          }

          if (eventType === "error") {
            let errorMessage = eventData;

            try {
              errorMessage = JSON.parse(eventData);
            } catch {
              // Keep raw value.
            }

            throw new Error(errorMessage);
          }

          if (eventType === "done") {
            setMessages((previous) => {
              const updated = [...previous];

              if (
                updated[assistantIndex]?.role ===
                "assistant"
              ) {
                updated[assistantIndex] = {
                  ...updated[assistantIndex],
                  streaming: false,
                };
              }

              return updated;
            });
          }
        }
      }
    } catch (err) {
      console.error("Regenerate failed:", err);

      setError(
        err instanceof Error
          ? err.message
          : "Unable to regenerate the answer."
      );

      setMessages((previous) => {
        const updated = [...previous];

        if (
          updated[assistantIndex]?.role === "assistant" &&
          !updated[assistantIndex].content
        ) {
          updated[assistantIndex] = {
            ...updated[assistantIndex],
            streaming: false,
          };
        }

        return updated;
      });
    } finally {
      setLoading(false);
      setOpenMenuIndex(null);
    }
  };


  /* ==========================================================
     SEND MESSAGE
  ========================================================== */

  const handleSend = async (initialMessage?: string) => {

    const query =
      (initialMessage ?? message).trim();


    /* --------------------------------------------------------
       VALIDATION
    -------------------------------------------------------- */

    if (!query) {
      return;
    }

    if (loading) {
      return;
    }


    console.log(
      "============================================"
    );

    console.log(
      "Sending query to backend:"
    );

    console.log(query);

    console.log(
      "Endpoint:",
      `${API_BASE_URL}/api/v1/rag/query/stream`
    );

    console.log(
      "============================================"
    );


    /* --------------------------------------------------------
       RESET
    -------------------------------------------------------- */

    setError("");

    setMessage("");

    setLoading(true);


    /* --------------------------------------------------------
       ADD USER + ONE ASSISTANT MESSAGE
       
       IMPORTANT:
       Only ONE assistant message is created.
       The loading indicator lives inside it.
    -------------------------------------------------------- */

    setMessages((previous) => [

      ...previous,

      {
        role: "user",
        content: query,
      },

      {
        role: "assistant",
        content: "",
        sources: [],
        streaming: true,
      },

    ]);


    try {

      /* ======================================================
         SEND REQUEST
      ====================================================== */

      const response =
        await fetch(
          `${API_BASE_URL}/api/v1/rag/query/stream`,
          {
            method: "POST",

            headers: {
              "Content-Type":
                "application/json",

              Accept:
                "text/event-stream",
            },

            body: JSON.stringify({

              query: query,

              k: 4,

              /*
               * null means:
               * Search across all Acts.
               */
              act: null,

            }),
          }
        );


      console.log(
        "Backend status:",
        response.status
      );


      /* ======================================================
         HTTP ERROR
      ====================================================== */

      if (!response.ok) {

        let errorMessage =
          `Backend returned HTTP ${response.status}`;


        try {

          const errorData =
            await response.json();


          if (errorData?.detail) {

            errorMessage =
              typeof errorData.detail === "string"
                ? errorData.detail
                : JSON.stringify(
                    errorData.detail
                  );

          }

        } catch {
          // Ignore JSON parse errors
        }


        throw new Error(
          errorMessage
        );

      }


      /* ======================================================
         STREAM CHECK
      ====================================================== */

      if (!response.body) {

        throw new Error(
          "Backend did not return a streaming response."
        );

      }


      /* ======================================================
         CREATE STREAM READER
      ====================================================== */

      const reader =
        response.body.getReader();


      const decoder =
        new TextDecoder();


      let buffer = "";


      /* ======================================================
         READ STREAM
      ====================================================== */

      while (true) {

        const {
          value,
          done,
        } =
          await reader.read();


        /* ----------------------------------------------------
           Stream finished
        ---------------------------------------------------- */

        if (done) {
          break;
        }


        /* ----------------------------------------------------
           Decode bytes
        ---------------------------------------------------- */

        buffer +=
          decoder.decode(
            value,
            {
              stream: true,
            }
          );


        /* ----------------------------------------------------
           SSE events use:

           \n\n

           as separator.
        ---------------------------------------------------- */

        const events =
          buffer.split(
            "\n\n"
          );


        /*
         * Last item may be incomplete.
         */
        buffer =
          events.pop() || "";


        /* ====================================================
           PROCESS EACH EVENT
        ==================================================== */

        for (
          const event of events
        ) {

          if (!event.trim()) {
            continue;
          }


          const lines =
            event.split("\n");


          let eventType =
            "message";


          let eventData =
            "";


          /* --------------------------------------------------
             Parse SSE
          -------------------------------------------------- */

          for (
            const line of lines
          ) {

            if (
              line.startsWith(
                "event:"
              )
            ) {

              eventType =
                line
                  .substring(6)
                  .trim();

            }


            if (
              line.startsWith(
                "data:"
              )
            ) {

              /*
               * Don't add extra spaces here.
               * The backend controls token spacing.
               */
              const rawData =
                line.startsWith("data: ")
                  ? line.substring(6)
                  : line.substring(5);

              /*
               * Preserve the exact whitespace emitted by
               * the backend so streamed words do not stick
               * together.
               */
              eventData += rawData;

            }

          }


          /* ==================================================
             SOURCES EVENT
          ================================================== */

          if (
            eventType ===
            "sources"
          ) {

            try {

              const sources:
                SourceDocument[] =
                JSON.parse(
                  eventData
                );


              setMessages(
                (previous) => {

                  const updated =
                    [...previous];


                  const lastIndex =
                    updated.length - 1;


                  /*
                   * Update the existing
                   * assistant message.
                   */

                  if (
                    updated[lastIndex]
                      ?.role ===
                    "assistant"
                  ) {

                    updated[lastIndex] = {

                      ...updated[lastIndex],

                      sources:
                        sources,

                    };

                  }


                  return updated;

                }
              );


            } catch (sourceError) {

              console.error(
                "Source parsing failed:",
                sourceError
              );

            }

          }


          /* ==================================================
             TOKEN EVENT
          ================================================== */

          if (
            eventType ===
            "token"
          ) {

            let token =
              "";


            try {

              token =
                JSON.parse(
                  eventData
                );

            } catch {

              token =
                eventData;

            }


            if (!token) {
              continue;
            }


            /* ------------------------------------------------
               Append token to SAME assistant message
            ------------------------------------------------ */

            setMessages(
              (previous) => {

                const updated =
                  [...previous];


                const lastIndex =
                  updated.length - 1;


                if (
                  updated[lastIndex]
                    ?.role ===
                  "assistant"
                ) {

                  updated[lastIndex] = {

                    ...updated[lastIndex],

                    content:
                      updated[lastIndex]
                        .content +
                      token,

                    streaming:
                      true,

                  };

                }


                return updated;

              }
            );

          }


          /* ==================================================
             ERROR EVENT
          ================================================== */

          if (
            eventType ===
            "error"
          ) {

            let errorMessage =
              eventData;


            try {

              errorMessage =
                JSON.parse(
                  eventData
                );

            } catch {
              // Keep raw value
            }


            throw new Error(
              errorMessage
            );

          }


          /* ==================================================
             DONE EVENT
          ================================================== */

          if (
            eventType ===
            "done"
          ) {

            console.log(
              "SSE streaming completed."
            );


            setMessages(
              (previous) => {

                const updated =
                  [...previous];


                const lastIndex =
                  updated.length - 1;


                if (
                  updated[lastIndex]
                    ?.role ===
                  "assistant"
                ) {

                  updated[lastIndex] = {

                    ...updated[lastIndex],

                    streaming:
                      false,

                  };

                }


                return updated;

              }
            );

          }

        }

      }


    } catch (err) {

      console.error(
        "SSE request failed:",
        err
      );


      const errorMessage =
        err instanceof Error
          ? err.message
          : "Unable to connect to backend.";


      setError(
        errorMessage
      );


      /* ------------------------------------------------------
         Remove empty assistant message
      ------------------------------------------------------ */

      setMessages(
        (previous) => {

          const updated =
            [...previous];


          const lastIndex =
            updated.length - 1;


          if (
            updated[lastIndex]
              ?.role ===
              "assistant" &&
            !updated[lastIndex]
              .content
          ) {

            updated.pop();

          }


          return updated;

        }
      );


    } finally {

      setLoading(false);

    }

  };

  useEffect(() => {
    const question = location.state?.question;

    if (
      typeof question === "string" &&
      question.trim() &&
      submittedRouteQuestion.current !== question &&
      messages.length === 0 &&
      !loading
    ) {
      submittedRouteQuestion.current = question;
      navigate("/chat", { replace: true, state: null });
      void handleSend(question);
    }
  }, [location.state, loading, messages.length]);


  /* ==========================================================
     KEYBOARD
  ========================================================== */

  const handleKeyDown = (
    event:
      React.KeyboardEvent<HTMLTextAreaElement>
  ) => {

    if (
      event.key === "Enter" &&
      !event.shiftKey
    ) {

      event.preventDefault();

      handleSend();

    }

  };


  /* ==========================================================
     NEW CHAT
  ========================================================== */

  const handleNewChat = () => {

    setMessages([]);

    setMessage("");

    setError("");

    setLoading(false);

  };


  /* ==========================================================
     SUGGESTION
  ========================================================== */

  const handleSuggestion = (
    question: string
  ) => {

    setMessage(
      question
    );

  };


  /* ==========================================================
     RENDER
  ========================================================== */

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="sticky top-0 z-10">
          <Header />
        </div>

        <div className="flex min-h-0 flex-1">
          <main className="scrollbar-hidden flex min-h-0 flex-1 flex-col overflow-y-auto bg-background">
            <div className="flex min-h-0 flex-1 flex-col transition duration-350 ease-out motion-safe:starting:translate-y-3.5 motion-safe:starting:opacity-0">
              <div className="shrink-0 border-b border-border bg-card px-8 py-5">
                <div className="flex items-center">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-muted">
                      <Scale size={21} className="text-foreground" />
                    </div>

                    <div>
                      <h2 className="text-[19px] font-semibold text-foreground">
                        Legal AI Assistant
                      </h2>
                      <p className="mt-1 text-[11px] text-muted-foreground">
                        Ask questions about Indian laws and legal provisions
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={handleNewChat}
                    className="ml-auto flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-[12px] font-medium text-foreground shadow-sm transition hover:bg-muted"
                  >
                    <Plus size={15} />
                    New Chat
                  </button>
                </div>
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto px-6 py-7">
                <div className="mx-auto max-w-[900px]">
                  {messages.length === 0 && (
                    <div className="flex min-h-[400px] flex-col items-center justify-center text-center">
                      <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-muted">
                        <MessageSquare size={27} className="text-foreground" />
                      </div>

                      <h2 className="text-[24px] font-semibold text-foreground">
                        How can I help you?
                      </h2>

                      <p className="mt-3 max-w-[560px] text-[13px] leading-6 text-muted-foreground">
                        Ask me about Indian laws, sections, legal procedures,
                        rights, or compare provisions across different Acts.
                      </p>

                      <div className="mt-7 grid w-full max-w-[700px] grid-cols-2 gap-3">
                        <Suggestion
                          title="What is Section 420?"
                          description="Understand cheating under IPC and its equivalent."
                          onClick={() => handleSuggestion("What is Section 420?")}
                        />

                        <Suggestion
                          title="My rights if I am arrested"
                          description="Understand your legal rights after arrest."
                          onClick={() =>
                            handleSuggestion("What are my rights if I am arrested?")
                          }
                        />

                        <Suggestion
                          title="Explain Article 21"
                          description="Understand the right to life and personal liberty."
                          onClick={() => handleSuggestion("Explain Article 21")}
                        />

                        <Suggestion
                          title="Compare IPC and BNS"
                          description="Find corresponding sections between the Acts."
                          onClick={() => handleSuggestion("Compare IPC and BNS")}
                        />
                      </div>
                    </div>
                  )}

                  <div className="space-y-5">
                    {messages.map((chatMessage, index) => (
                      <div
                        key={index}
                        className={
                          chatMessage.role === "user"
                            ? "flex justify-end"
                            : "flex justify-start"
                        }
                      >
                        {chatMessage.role === "user" ? (
                          <div className="max-w-[75%] rounded-2xl rounded-br-md bg-slate-900 px-5 py-3 text-[13px] leading-6 text-white shadow-sm dark:bg-slate-700">
                            {chatMessage.content}
                          </div>
                        ) : (
                          <div className="w-full max-w-[850px]">
                            <div className="rounded-2xl rounded-bl-md border border-border bg-card p-6 shadow-sm">
                              <div className="mb-4 flex items-center gap-3">
                                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-muted">
                                  <Scale size={18} className="text-foreground" />
                                </div>

                                <div>
                                  <p className="text-[13px] font-semibold text-foreground">
                                    Indian Legal AI
                                  </p>
                                  <p className="text-[10px] text-muted-foreground">
                                    {chatMessage.streaming
                                      ? "Generating answer..."
                                      : "Based on retrieved legal sources"}
                                  </p>
                                </div>
                              </div>

                              {chatMessage.streaming && !chatMessage.content && (
                                <div className="flex items-center gap-3 py-2 text-[12px] text-muted-foreground">
                                  <Loader2 size={15} className="animate-spin" />
                                  Searching legal sources...
                                </div>
                              )}

                              {chatMessage.content && (
                                <div className="text-[14px] leading-7 text-foreground/90">
                                  <ReactMarkdown
                                    components={{
                                      h1: ({ children }) => (
                                        <h1 className="mb-4 text-xl font-bold text-foreground">
                                          {children}
                                        </h1>
                                      ),
                                      h2: ({ children }) => (
                                        <h2 className="mb-3 mt-5 text-lg font-semibold text-foreground">
                                          {children}
                                        </h2>
                                      ),
                                      h3: ({ children }) => (
                                        <h3 className="mb-2 mt-4 text-base font-semibold text-foreground">
                                          {children}
                                        </h3>
                                      ),
                                      p: ({ children }) => (
                                        <p className="mb-3">{children}</p>
                                      ),
                                      ul: ({ children }) => (
                                        <ul className="mb-4 ml-5 list-disc space-y-2">
                                          {children}
                                        </ul>
                                      ),
                                      ol: ({ children }) => (
                                        <ol className="mb-4 ml-5 list-decimal space-y-2">
                                          {children}
                                        </ol>
                                      ),
                                      li: ({ children }) => (
                                        <li className="pl-1">{children}</li>
                                      ),
                                      strong: ({ children }) => (
                                        <strong className="font-semibold text-foreground">
                                          {children}
                                        </strong>
                                      ),
                                      blockquote: ({ children }) => (
                                        <blockquote className="my-4 border-l-4 border-border bg-muted px-4 py-3 text-muted-foreground">
                                          {children}
                                        </blockquote>
                                      ),
                                    }}
                                  >
                                    {chatMessage.content}
                                  </ReactMarkdown>

                                  {chatMessage.streaming && (
                                    <span className="ml-1 inline-block h-4 w-[2px] animate-pulse bg-slate-400 align-middle" />
                                  )}
                                </div>
                              )}

                              {!chatMessage.streaming && chatMessage.content && (
                                <div className="relative mt-4 flex items-center gap-1 border-t border-border pt-3">
                                  <button
                                    type="button"
                                    onClick={() => handleCopy(chatMessage.content, index)}
                                    title={copiedIndex === index ? "Copied" : "Copy"}
                                    className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
                                  >
                                    {copiedIndex === index ? (
                                      <Check size={16} />
                                    ) : (
                                      <Copy size={16} />
                                    )}
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() => handleFeedback(index, "up")}
                                    title="Good response"
                                    className={`flex h-8 w-8 items-center justify-center rounded-lg transition hover:bg-muted ${
                                      feedback[index] === "up"
                                        ? "bg-muted text-foreground"
                                        : "text-muted-foreground hover:text-foreground"
                                    }`}
                                  >
                                    <ThumbsUp size={16} />
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() => handleFeedback(index, "down")}
                                    title="Bad response"
                                    className={`flex h-8 w-8 items-center justify-center rounded-lg transition hover:bg-muted ${
                                      feedback[index] === "down"
                                        ? "bg-muted text-foreground"
                                        : "text-muted-foreground hover:text-foreground"
                                    }`}
                                  >
                                    <ThumbsDown size={16} />
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() => handleShare(chatMessage.content)}
                                    title="Share"
                                    className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
                                  >
                                    <Share2 size={16} />
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() => handleRegenerate(index)}
                                    disabled={loading}
                                    title="Regenerate"
                                    className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
                                  >
                                    <RotateCcw size={16} />
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() =>
                                      setOpenMenuIndex(
                                        openMenuIndex === index ? null : index
                                      )
                                    }
                                    title="More"
                                    className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
                                  >
                                    <MoreHorizontal size={17} />
                                  </button>

                                  {openMenuIndex === index && (
                                    <div className="absolute bottom-11 left-0 z-20 min-w-[150px] rounded-lg border border-border bg-card p-1 shadow-lg">
                                      <button
                                        type="button"
                                        onClick={() => handleCopy(chatMessage.content, index)}
                                        className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-[11px] text-foreground hover:bg-muted"
                                      >
                                        <Copy size={13} />
                                        Copy response
                                      </button>

                                      <button
                                        type="button"
                                        onClick={() => handleRegenerate(index)}
                                        disabled={loading}
                                        className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-[11px] text-foreground hover:bg-muted disabled:opacity-40"
                                      >
                                        <RotateCcw size={13} />
                                        Regenerate
                                      </button>
                                    </div>
                                  )}
                                </div>
                              )}

                              {!chatMessage.streaming &&
                                chatMessage.sources &&
                                chatMessage.sources.length > 0 && (
                                  <div className="mt-6 border-t border-border pt-5">
                                    <h3 className="mb-3 flex items-center gap-2 text-[13px] font-semibold text-foreground">
                                      <FileText size={15} />
                                      Retrieved Sources
                                    </h3>

                                    <div className="space-y-2">
                                      {chatMessage.sources.map((source, sourceIndex) => (
                                        <details
                                          key={sourceIndex}
                                          className="rounded-lg border border-border bg-muted/40"
                                        >
                                          <summary className="cursor-pointer px-4 py-3 text-[12px] font-medium text-foreground">
                                            <span>
                                              {/^\d/.test(source.section ?? "") &&
                                                (source.act?.includes("Constitution of India") ? "Article " : "Section ")}
                                              {source.section || "Unknown"}
                                              {source.title && `: ${source.title}`}
                                            </span>

                                            {source.act && (
                                              <span className="ml-2 text-muted-foreground">
                                                · {source.act}
                                              </span>
                                            )}
                                          </summary>

                                          <div className="border-t border-border px-4 py-4">
                                            <p className="whitespace-pre-wrap text-[12px] leading-6 text-foreground/80">
                                              {source.content}
                                            </p>

                                            {source.url ? (
                                              <a
                                                href={source.url}
                                                target="_blank"
                                                rel="noreferrer"
                                                className="mt-3 inline-block text-[11px] text-primary underline"
                                              >
                                                View on India Code
                                              </a>
                                            ) : (
                                              source.page != null && (
                                                <p className="mt-3 text-[11px] text-muted-foreground">
                                                  Official PDF, page {source.page}
                                                </p>
                                              )
                                            )}
                                          </div>
                                        </details>
                                      ))}
                                    </div>
                                  </div>
                                )}
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>

                  {error && (
                    <div className="mt-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-[12px] leading-5 text-red-700">
                      <strong>Request failed:</strong> {error}
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-auto shrink-0 border-t border-border bg-card px-6 py-2">
                <div className="mx-auto max-w-[900px]">
                  <div className="rounded-xl border border-border bg-card shadow-sm">
                    <textarea
                      value={message}
                      onChange={(event) => setMessage(event.target.value)}
                      onKeyDown={handleKeyDown}
                      placeholder="Ask a legal question..."
                      rows={3}
                      disabled={loading}
                      className="w-full resize-none rounded-t-xl bg-transparent px-4 py-4 text-[13px] text-foreground outline-none placeholder:text-muted-foreground disabled:bg-muted/50"
                    />

                    <div className="flex items-center justify-between border-t border-border px-3 py-2">
                      <button
                        type="button"
                        className="flex items-center gap-2 rounded-lg px-3 py-2 text-[11px] text-muted-foreground transition hover:bg-muted hover:text-foreground"
                      >
                        <Paperclip size={14} />
                        Attach PDF
                      </button>

                      <button
                        type="button"
                        onClick={() => void handleSend()}
                        disabled={!message.trim() || loading}
                        className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[11px] font-medium text-primary-foreground transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {loading ? (
                          <Loader2 size={14} className="animate-spin" />
                        ) : (
                          <Send size={14} />
                        )}
                        {loading ? "Thinking..." : "Ask AI"}
                      </button>
                    </div>
                  </div>

                  <p className="mt-3 text-center text-[10px] text-muted-foreground">
                    AI-generated legal information may not constitute legal advice.
                    Verify important matters with official sources or a qualified lawyer.
                  </p>
                </div>
              </div>
            </div>
          </main>

          <RightPanel />
        </div>
      </div>
    </div>
  );
}


/* ============================================================
   SUGGESTION CARD
============================================================ */

function Suggestion({
  title,
  description,
  onClick,
}: {
  title: string;
  description: string;
  onClick: () => void;
}) {

  return (

    <button
      type="button"
      onClick={onClick}
      className="group rounded-xl border border-border bg-card p-4 text-left shadow-sm transition hover:-translate-y-[1px] hover:border-primary/40 hover:shadow"
    >
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground">
          <MessageSquare
            size={15}
          />
        </div>
        <div>
          <p className="text-[12px] font-semibold text-foreground">
            {title}
          </p>


          <p className="mt-1 text-[10px] leading-5 text-muted-foreground">
            {description}
          </p>

        </div>

      </div>

    </button>

  );
}


