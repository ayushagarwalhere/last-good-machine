import React from "react";
import { Composition, continueRender, delayRender, staticFile } from "remotion";
import { Film, Thumbnail } from "./Film";
import { FPS, TL } from "./lib";

// Silkscreen is the product's own display font (OFL), shipped in public/fonts.
const handle = delayRender("Silkscreen");
new FontFace("Silkscreen", `url(${staticFile("fonts/Silkscreen-Regular.ttf")})`).load()
  .then((f) => { (document.fonts as unknown as { add: (x: FontFace) => void }).add(f); continueRender(handle); })
  .catch(() => continueRender(handle));

export const Root: React.FC = () => (
  <>
    <Composition id="Film" component={Film} durationInFrames={Math.round(TL.duration * FPS)} fps={FPS} width={1920} height={1080} />
    <Composition id="Thumbnail" component={Thumbnail} durationInFrames={1} fps={FPS} width={1920} height={1080} />
  </>
);
