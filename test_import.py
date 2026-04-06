import sys, os
sys.path.append(os.path.join(os.path.dirname(__file__), 'OpenVoice'))
try:
    import openvoice.se_extractor as se_extractor
    from openvoice.api import ToneColorConverter
    print("OpenVoice imported successfully!")
except Exception as e:
    import traceback
    traceback.print_exc()
