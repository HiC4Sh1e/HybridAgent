class Switch:
    def __init__(self,queue,generation):
        if type(generation) is not int or generation<0:raise ValueError("generation")
        self.current=queue
        self.generation=generation

    def install(self,generation,state):
        if type(generation) is not int or generation<=self.generation:
            return False
        try:
            for value,wanted in [(state['version'],2),(state['engine']['version'],1),
                                 (state['prefill_chunk'],self.current.engine.config.prefill_chunk)]:
                if type(value) is not int or value!=wanted:return False
            self.current.import_state(state)
        except Exception:
            return False
        self.generation=generation
        return True
