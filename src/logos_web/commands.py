from argparse import ArgumentParser

from logos_cli.abstract import AbstractCommand


class HelloCommand(AbstractCommand):

    def define_arguments(self, argument_parser: ArgumentParser) -> None:
        argument_parser.add_argument('--name', default='Anonymous', type=str)
        super().define_arguments(argument_parser)

    def execute(self) -> None:
        print('Hello,', self.arguments.name)
