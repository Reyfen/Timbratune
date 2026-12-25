namespace Reyfen.Timbratune.Core.Analysis;

/// <summary>Optional live pitch-only session. Append and update serially on one worker.</summary>
public interface IPitchPreview
{
    ILiveAnalysis StartPitch(int rate);
}
