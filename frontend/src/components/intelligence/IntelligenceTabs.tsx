
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  Calendar,
  CheckCircle2,
  Coins,
  GraduationCap,
  ListChecks,
  Loader2,
  MapPin,
  RefreshCw,
  Sparkles,
  Tag,
  Users,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api } from "@/lib/api";
import { useClerkSafeAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentDetail, Quiz, QuizGradeResult } from "@/types/api";

export function SummaryTab({ document }: { document: DocumentDetail }) {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();

  const summarizeMutation = useMutation({
    mutationFn: () => api.summarizeDocument(document.id, getToken),
    onSuccess: () => {
      toast.success("Summary updated.");
      void queryClient.invalidateQueries({
        queryKey: ["document", document.id],
      });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not generate summary.");
    },
  });

  const summary = document.summary;

  return (
    <div className="space-y-4 overflow-y-auto p-1">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">Executive Summary</h3>
          <p className="text-xs text-muted-foreground">
            Automatically distilled overview, key takeaways, and topics.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => summarizeMutation.mutate()}
          disabled={summarizeMutation.isPending}
          className="gap-1.5 text-xs"
        >
          {summarizeMutation.isPending ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" />
          )}
          {summary ? "Regenerate" : "Generate Summary"}
        </Button>
      </div>

      {!summary ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-10 text-center">
            <Sparkles className="mb-2 h-6 w-6 text-primary" />
            <p className="text-sm font-medium">No summary generated yet</p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Click “Generate Summary” to synthesize key insights using Gemini.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Overview
              </CardTitle>
            </CardHeader>
            <CardContent className="text-sm leading-relaxed">
              {summary.overview}
            </CardContent>
          </Card>

          {summary.key_points.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  Key Takeaways
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-sm">
                  {summary.key_points.map((point, index) => (
                    <li
                      key={`${index}-${point}`}
                      className="flex items-start gap-2"
                    >
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          {summary.topics.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {summary.topics.map((topic) => (
                <Badge key={topic} variant="secondary">
                  {topic}
                </Badge>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function EntitiesTab({ document }: { document: DocumentDetail }) {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();

  const extractMutation = useMutation({
    mutationFn: () => api.extractEntities(document.id, getToken),
    onSuccess: () => {
      toast.success("Key information extracted.");
      void queryClient.invalidateQueries({
        queryKey: ["document", document.id],
      });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not extract entities.");
    },
  });

  const entities = document.entities;

  const groups = entities
    ? [
        { label: "People", items: entities.people, icon: Users },
        {
          label: "Organizations",
          items: entities.organizations,
          icon: Building2,
        },
        { label: "Dates", items: entities.dates, icon: Calendar },
        {
          label: "Financials & Amounts",
          items: entities.amounts,
          icon: Coins,
        },
        { label: "Locations", items: entities.locations, icon: MapPin },
        { label: "Key Terms", items: entities.key_terms, icon: Tag },
        {
          label: "Action Items",
          items: entities.action_items,
          icon: ListChecks,
        },
      ]
    : [];

  return (
    <div className="space-y-4 overflow-y-auto p-1">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">
            Key Information & Entities
          </h3>
          <p className="text-xs text-muted-foreground">
            Structured extraction of stakeholders, dates, monetary values, and tasks.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => extractMutation.mutate()}
          disabled={extractMutation.isPending}
          className="gap-1.5 text-xs"
        >
          {extractMutation.isPending ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Sparkles className="h-3.5 w-3.5" />
          )}
          {entities ? "Re-extract" : "Extract Entities"}
        </Button>
      </div>

      {!entities ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-10 text-center">
            <ListChecks className="mb-2 h-6 w-6 text-primary" />
            <p className="text-sm font-medium">
              No entities extracted yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Run structured extraction to pull out people, dates, amounts, and action items.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {groups.map((group) => {
            const Icon = group.icon;

            return (
              <Card key={group.label}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                    <Icon className="h-3.5 w-3.5 text-primary" />
                    {group.label}
                  </CardTitle>
                </CardHeader>

                <CardContent>
                  {group.items.length === 0 ? (
                    <span className="text-xs text-muted-foreground">
                      None detected
                    </span>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {group.items.map((value, index) => (
                        <Badge
                          key={`${group.label}-${index}-${value}`}
                          variant="secondary"
                          className="text-xs font-normal"
                        >
                          {value}
                        </Badge>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function QuizTab({ document }: { document: DocumentDetail }) {
  const { getToken } = useClerkSafeAuth();
  const queryClient = useQueryClient();
  const { setActiveViewerPage } = useUIStore();

  const [difficulty, setDifficulty] = useState<
    "easy" | "medium" | "hard"
  >("medium");
  const [numQuestions, setNumQuestions] = useState("5");
  const [activeQuiz, setActiveQuiz] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [gradeResult, setGradeResult] = useState<QuizGradeResult | null>(
    null
  );

  const quizQueryKey = ["quizzes", document.workspace_id, document.id];

  // Clear quiz-specific state when the selected document changes.
  useEffect(() => {
    setActiveQuiz(null);
    setAnswers({});
    setGradeResult(null);
  }, [document.id]);

  const { data: quizzes = [], isLoading: quizzesLoading } = useQuery({
    queryKey: quizQueryKey,
    queryFn: () =>
      api.listQuizzes(document.workspace_id, document.id, getToken),
    enabled: Boolean(document.id && document.workspace_id),
  });

  const currentQuiz = activeQuiz || quizzes[0] || null;

  const generateMutation = useMutation({
    mutationFn: async () => {
      const quiz = await api.generateQuiz(
        {
          workspace_id: document.workspace_id,
          document_id: document.id,
          num_questions: Number(numQuestions),
          difficulty,
        },
        getToken
      );

      return {
        quiz,
        documentId: document.id,
      };
    },
    onSuccess: ({ quiz, documentId }) => {
      // Prevent an old request from changing the newly selected document's UI.
      if (documentId !== document.id) return;

      setActiveQuiz(quiz);
      setAnswers({});
      setGradeResult(null);

      void queryClient.invalidateQueries({
        queryKey: quizQueryKey,
      });

      toast.success("Quiz generated!");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not generate quiz.");
    },
  });

  const gradeMutation = useMutation({
    mutationFn: async () => {
      if (!currentQuiz) {
        throw new Error("No quiz selected.");
      }

      const quizId = currentQuiz.id;
      const result = await api.gradeQuiz(quizId, answers, getToken);

      return {
        result,
        quizId,
        documentId: document.id,
      };
    },
    onSuccess: ({ result, quizId, documentId }) => {
      if (
        documentId !== document.id ||
        quizId !== currentQuiz?.id
      ) {
        return;
      }

      setGradeResult(result);
      toast.success(
        `Scored ${result.score}/${result.total} (${result.percentage}%)`
      );
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not grade quiz.");
    },
  });

  const handleRetake = () => {
    setAnswers({});
    setGradeResult(null);
  };

  const handleGenerateQuiz = () => {
    setActiveQuiz(null);
    setAnswers({});
    setGradeResult(null);
    generateMutation.mutate();
  };

  const allQuestionsAnswered =
    Boolean(currentQuiz) &&
    currentQuiz!.questions.length > 0 &&
    currentQuiz!.questions.every(
      (question) => Boolean(answers[question.id]?.trim())
    );

  return (
    <div className="space-y-4 overflow-y-auto p-1">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">
            Comprehension Quiz
          </h3>
          <p className="text-xs text-muted-foreground">
            Test understanding with document-grounded questions and page references.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Select
            value={difficulty}
            onValueChange={(value) =>
              setDifficulty(value as "easy" | "medium" | "hard")
            }
            disabled={generateMutation.isPending}
          >
            <SelectTrigger className="h-8 w-28 text-xs">
              <SelectValue />
            </SelectTrigger>

            <SelectContent>
              <SelectItem value="easy">Easy</SelectItem>
              <SelectItem value="medium">Medium</SelectItem>
              <SelectItem value="hard">Hard</SelectItem>
            </SelectContent>
          </Select>

          <Select
            value={numQuestions}
            onValueChange={setNumQuestions}
            disabled={generateMutation.isPending}
          >
            <SelectTrigger className="h-8 w-20 text-xs">
              <SelectValue />
            </SelectTrigger>

            <SelectContent>
              <SelectItem value="3">3 Qs</SelectItem>
              <SelectItem value="5">5 Qs</SelectItem>
              <SelectItem value="8">8 Qs</SelectItem>
            </SelectContent>
          </Select>

          <Button
            size="sm"
            onClick={handleGenerateQuiz}
            disabled={generateMutation.isPending || gradeMutation.isPending}
            className="h-8 gap-1.5 text-xs"
          >
            {generateMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <GraduationCap className="h-3.5 w-3.5" />
            )}
            Generate Quiz
          </Button>
        </div>
      </div>

      {quizzesLoading && !currentQuiz ? (
        <div className="space-y-3">
          <Card>
            <CardContent className="space-y-3 py-5">
              <div className="h-4 w-1/2 animate-pulse rounded bg-muted" />
              <div className="h-8 w-full animate-pulse rounded bg-muted" />
              <div className="h-8 w-full animate-pulse rounded bg-muted" />
            </CardContent>
          </Card>
        </div>
      ) : !currentQuiz ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-10 text-center">
            <GraduationCap className="mb-2 h-6 w-6 text-primary" />
            <p className="text-sm font-medium">
              No quizzes generated yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Choose a difficulty level and generate study or review questions from this document.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {gradeResult && (
            <Card className="border-primary/30 bg-primary/5">
              <CardContent className="flex items-center justify-between py-3">
                <div className="text-sm font-medium">
                  Quiz Score: {gradeResult.score} / {gradeResult.total} (
                  {gradeResult.percentage}%)
                </div>

                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={handleRetake}
                >
                  Retake
                </Button>
              </CardContent>
            </Card>
          )}

          {currentQuiz.questions.map((question, index) => {
            const graded = gradeResult?.results.find(
              (result) => result.question_id === question.id
            );

            return (
              <Card key={question.id}>
                <CardContent className="space-y-2.5 pt-4">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium">
                      {index + 1}. {question.question}
                    </p>

                    <button
                      type="button"
                      onClick={() =>
                        setActiveViewerPage(question.page_number)
                      }
                      className="shrink-0 rounded border border-border px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground hover:border-primary/50 hover:text-primary"
                    >
                      p.{question.page_number}
                    </button>
                  </div>

                  <div className="grid gap-1.5">
                    {question.options.map((option) => {
                      const selected = answers[question.id] === option;
                     const isCorrectOption =
  graded !== undefined &&
  option === graded.correct_answer;

const isWrongSelected =
  graded !== undefined &&
  selected &&
  !graded.is_correct;

                      return (
                        <button
                          key={option}
                          type="button"
                          disabled={Boolean(gradeResult) || gradeMutation.isPending}
                          onClick={() =>
                            setAnswers((previous) => ({
                              ...previous,
                              [question.id]: option,
                            }))
                          }
                          className={cn(
                            "flex items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition-colors",
                            selected &&
                              !graded &&
                              "border-primary bg-primary/10 font-medium",
                            !selected &&
                              !graded &&
                              "border-border hover:bg-accent/60",
                            isCorrectOption &&
                              "border-emerald-500/50 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
                            isWrongSelected &&
                              "border-destructive/50 bg-destructive/10 text-destructive"
                          )}
                        >
                          <span>{option}</span>

                          {isCorrectOption && (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                          )}

                          {isWrongSelected && (
                            <XCircle className="h-3.5 w-3.5 text-destructive" />
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {graded && (
                    <p className="rounded-md bg-muted/60 px-2.5 py-1.5 text-xs text-muted-foreground">
                      {graded.explanation}
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })}

          {!gradeResult && (
            <div className="flex justify-end">
              <Button
                onClick={() => gradeMutation.mutate()}
                disabled={
                  !allQuestionsAnswered ||
                  gradeMutation.isPending ||
                  generateMutation.isPending
                }
              >
                {gradeMutation.isPending ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Grading...
                  </>
                ) : (
                  "Submit Answers"
                )}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
