import type { PipelineState, PipelineStatusPayload, StepPayload } from '../types/pipeline';

/** Status events leave the current tables, images and edited parameters intact. */
export async function mergePipelineStatus(
  state: PipelineState,
  payload: PipelineStatusPayload,
  loadStep: (stepIndex: number) => Promise<StepPayload>,
) {
  if (String(payload.id) !== state.id) return;
  state.status = payload.status;
  state.currentStep = payload.current_step;
  state.updatedAt = new Date(payload.updated_at);
  for (const update of payload.steps) {
    const step = state.steps[update.step_index];
    if (!step) continue;
    const taskChanged = update.task_id !== step.taskId;
    const finished = ['completed', 'error', 'pending'].includes(update.status);
    const needsResult = update.result_version !== step.resultVersion || (
      finished && (update.status !== step.status || update.task_id !== step.taskId)
    );
    step.taskId = update.task_id;
    step.errorMessage = update.error_message || undefined;
    if (update.completed_at !== undefined) {
      step.completedAt = update.completed_at;
    }
    if (update.logs || update.log_reset || taskChanged) {
      step.result = {
        ...step.result,
        logs: [...(update.log_reset || taskChanged ? [] : step.result?.logs || []), ...(update.logs || [])],
      };
    }
    const accumulatedLogs = step.result?.logs || [];
    if (needsResult) {
      const details = await loadStep(update.step_index);
      const nextResult = details.result_data;
      const incomingLogs = nextResult?.logs || [];
      const shouldPreserveLogs =
        !taskChanged &&
        details.status !== 'pending' &&
        incomingLogs.length === 0 &&
        accumulatedLogs.length > 0;
      step.params = { ...step.params, ...details.params };
      step.result = shouldPreserveLogs
        ? { ...(nextResult || {}), logs: accumulatedLogs }
        : nextResult;
      step.resultVersion = details.result_version;
      step.completedAt = details.completed_at ?? update.completed_at ?? step.completedAt;
      step.status = details.status;
      step.taskId = details.task_id;
      step.errorMessage = details.error_message || undefined;
    } else {
      step.status = update.status;
    }
  }
}
