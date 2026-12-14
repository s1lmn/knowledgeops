"""Create a 68-second video from screenshots recorded by the browser smoke."""
from pathlib import Path
from PIL import Image
import subprocess,tempfile
frames=Path('docs')
names=['01-answer.png','02-refusal.png','03-draft.png','04-eval.png','05-mobile.png']
with tempfile.TemporaryDirectory() as t:
    p=Path(t);clip_list=[]
    for i,(n,s) in enumerate(zip(names,[13,13,16,18,8])):
        image=Image.open(frames/n).convert('RGB');image.thumbnail((1248,696))
        canvas=Image.new('RGB',(1280,720),'#edf1f6');canvas.paste(image,((1280-image.width)//2,(720-image.height)//2))
        canvas.save(p/f'{i}.jpg')
        subprocess.run(['ffmpeg','-v','error','-loop','1','-framerate','30','-i',str(p/f'{i}.jpg'),'-t',str(s),'-c:v','libx264','-pix_fmt','yuv420p','-threads','2','-y',str(p/f'{i}.mp4')],check=True)
        clip_list.append(f"file {i}.mp4")
    (p/'list.txt').write_text('\n'.join(clip_list))
    subprocess.run(['ffmpeg','-v','error','-f','concat','-safe','1','-i',str(p/'list.txt'),'-c','copy','-movflags','+faststart','-y',str(frames/'walkthrough.mp4')],check=True)
