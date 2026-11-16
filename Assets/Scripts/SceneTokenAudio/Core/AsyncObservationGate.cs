using System;
using System.Threading;
using System.Threading.Tasks;

namespace SceneTokenAudio
{
    // One request in flight, no pending queue. Results carry the captured session/revision.
    // Backend must observe cancellation; an ignoring backend retains the slot until completion.
    public sealed class AsyncObservationGate
    {
        private int busy;
        public bool IsBusy => Volatile.Read(ref busy) != 0;
        public async Task<string> TryRun(Func<CancellationToken, Task<string>> backend,
            TimeSpan timeout, CancellationToken cancellation)
        {
            if (backend == null || timeout <= TimeSpan.Zero || timeout.TotalMilliseconds > int.MaxValue)
                throw new ArgumentException("Backend and finite positive timeout required.");
            if (Interlocked.CompareExchange(ref busy, 1, 0) != 0) return null;
            CancellationTokenSource linked = null;
            Task<string> work = null;
            bool releaseHere = true;
            try
            {
                linked = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
                linked.CancelAfter(timeout);
                work = backend(linked.Token);
                if (work == null) throw new ArgumentException("Backend returned no task.");
                var deadline = Task.Delay(timeout, linked.Token);
                if (await Task.WhenAny(work, deadline).ConfigureAwait(false) != work)
                {
                    linked.Cancel();
                    releaseHere = false;
                    var held = linked;
                    _ = work.ContinueWith(completed => {
                        var ignored = completed.Exception;
                        held.Dispose();
                        Interlocked.Exchange(ref busy, 0);
                    }, CancellationToken.None, TaskContinuationOptions.ExecuteSynchronously, TaskScheduler.Default);
                    return null;
                }
                linked.Token.ThrowIfCancellationRequested();
                var result = await work.ConfigureAwait(false);
                linked.Cancel(); // Release the unused delay timer after fast completion.
                return result;
            }
            catch (OperationCanceledException) { return null; }
            finally
            {
                if (releaseHere) { linked?.Dispose(); Interlocked.Exchange(ref busy, 0); }
            }
        }
    }
}
