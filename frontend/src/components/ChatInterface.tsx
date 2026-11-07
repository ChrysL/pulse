import React, { useState, useRef, useEffect } from 'react';
import { Send, User, RotateCcw, Sparkles } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import clsx from 'clsx';
import type { Activity } from '../App';


interface Message {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    timestamp: Date;
}

interface ChatInterfaceProps {
    onActivityUpdate: (activity: Activity | null) => void;
}

export function ChatInterface({ onActivityUpdate }: ChatInterfaceProps) {
    const [input, setInput] = useState('');
    const [sessionId, setSessionId] = useState<string | null>(null);
    const [messages, setMessages] = useState<Message[]>([
        {
            id: '1',
            role: 'assistant',
            content: 'Hello! I\'m Pulse, your Strava AI Assistant. How can I help you?',
            timestamp: new Date()
        }
    ]);
    const [isLoading, setIsLoading] = useState(false);
    const messagesEndRef = useRef<HTMLDivElement>(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    const handleNewChat = () => {
        setSessionId(null);
        setMessages([
            {
                id: Date.now().toString(),
                role: 'assistant',
                content: "Hello! I'm Pulse, your Strava AI Assistant. How can I help you?",
                timestamp: new Date()
            }
        ]);
        onActivityUpdate(null);
    };

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!input.trim() || isLoading) return;

        const userMessage: Message = {
            id: Date.now().toString(),
            role: 'user',
            content: input,
            timestamp: new Date()
        };

        setMessages(prev => [...prev, userMessage]);
        setInput('');
        setIsLoading(true);

        try {
            const response = await fetch('/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    message: input,
                    session_id: sessionId,
                }),
            });

            if (!response.ok) {
                throw new Error('Failed to get response');
            }

            const data = await response.json();
            console.log('Chat response received:', data);

            // Persist session ID across turns
            if (data.session_id) {
                setSessionId(data.session_id);
            }

            // Update activity sidebar if activity data is present
            if (data.activity) {
                console.log('Updating activity sidebar with:', data.activity);
                onActivityUpdate(data.activity);
            } else {
                console.log('No activity data in response');
            }

            const botMessage: Message = {
                id: (Date.now() + 1).toString(),
                role: 'assistant',
                content: data.text || "I'm sorry, I couldn't process that.",
                timestamp: new Date()
            };
            setMessages(prev => [...prev, botMessage]);
        } catch (error) {
            console.error('Error:', error);
            const errorMessage: Message = {
                id: (Date.now() + 1).toString(),
                role: 'assistant',
                content: "Sorry, I'm having trouble connecting to the agent. Please make sure the backend is running.",
                timestamp: new Date()
            };
            setMessages(prev => [...prev, errorMessage]);
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="flex flex-col h-full bg-slate-900 rounded-xl overflow-hidden border border-slate-800 shadow-xl">
            {/* Conversation Control Header */}
            <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-800 bg-slate-900/60 backdrop-blur-sm">
                <div className="flex items-center gap-2">
                    <Sparkles size={15} className="text-primary" />
                    <span className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
                        Coach Conversation {sessionId ? '• Active' : ''}
                    </span>
                </div>
                <button
                    type="button"
                    onClick={handleNewChat}
                    title="Start a new conversation session"
                    className="flex items-center gap-1.5 px-2.5 py-1 text-xs rounded-md bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition-colors"
                >
                    <RotateCcw size={13} />
                    New Chat
                </button>
            </div>

            {/* Messages Area */}
            <div className="flex-1 overflow-y-auto p-4 space-y-6 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
                {messages.map((message) => (
                    <div
                        key={message.id}
                        className={clsx(
                            "flex gap-4 max-w-3xl mx-auto",
                            message.role === 'user' ? "flex-row-reverse" : "flex-row"
                        )}
                    >
                        {/* Avatar */}
                        <div className={clsx(
                            "w-12 h-12 rounded-full flex items-center justify-center flex-shrink-0 overflow-hidden",
                            message.role === 'user' ? "bg-primary text-white" : "bg-slate-700"
                        )}>
                            {message.role === 'user' ? (
                                <User size={16} />
                            ) : (
                                <img src="/agent-icon.png" alt="Agent" className="w-full h-full object-cover" />
                            )}
                        </div>

                        {/* Message Bubble */}
                        <div className={clsx(
                            "flex-1 px-4 py-3 rounded-2xl text-sm leading-relaxed",
                            message.role === 'user'
                                ? "bg-primary text-white rounded-tr-none"
                                : "bg-slate-800 text-slate-200 rounded-tl-none border border-slate-700"
                        )}>
                            <div
                                className="prose prose-invert prose-sm max-w-none prose-p:my-1 prose-strong:text-white"
                            >
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm]}
                                    components={{
                                        img: ({ src, alt }) => (
                                            <img
                                                src={src}
                                                alt={alt || 'chart'}
                                                style={{ maxWidth: '100%', borderRadius: '8px', marginTop: '8px' }}
                                            />
                                        ),
                                    }}
                                >
                                    {message.content}
                                </ReactMarkdown>
                            </div>
                        </div>
                    </div>
                ))}
                {isLoading && (
                    <div className="flex gap-4 max-w-3xl mx-auto">
                        <div className="w-12 h-12 rounded-full bg-slate-700 flex items-center justify-center flex-shrink-0 overflow-hidden">
                            <img src="/agent-icon.png" alt="Agent" className="w-full h-full object-cover" />
                        </div>
                        <div className="bg-slate-800 px-4 py-3 rounded-2xl rounded-tl-none border border-slate-700 flex items-center gap-2">
                            <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                            <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                            <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                        </div>
                    </div>
                )}
                <div ref={messagesEndRef} />
            </div>

            {/* Input Area */}
            <div className="p-4 bg-slate-900 border-t border-slate-800">
                <form onSubmit={handleSubmit} className="max-w-3xl mx-auto relative">
                    <input
                        type="text"
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        placeholder="Ask about your training..."
                        className="w-full bg-slate-800 text-slate-200 placeholder-slate-500 rounded-xl pl-4 pr-12 py-3.5 focus:outline-none focus:ring-2 focus:ring-primary/50 border border-slate-700 transition-all"
                    />
                    <button
                        type="submit"
                        disabled={!input.trim() || isLoading}
                        className="absolute right-2 top-1/2 -translate-y-1/2 p-2 bg-transparent text-slate-400 hover:text-primary disabled:opacity-50 disabled:hover:text-slate-400 transition-colors"
                    >
                        <Send size={20} />
                    </button>
                </form>
            </div>
        </div>
    );
}
